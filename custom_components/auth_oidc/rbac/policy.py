"""Dashboard access decisions, independent of Home Assistant internals."""


class Policy:  # pylint: disable=too-few-public-methods
    """Combine direct and group-based dashboard grants."""

    def __init__(self, config, groups_for_user=None):
        self.enabled = config.get("enabled", True)
        self.roles = config["roles"]
        self.users = config.get("users", {})
        self.oidc_groups = config.get("oidc_groups", {})
        self.scopes = config.get("scopes", {})
        self.groups_for_user = groups_for_user or (lambda user: set())

    def allows(self, user, path):
        """Decide access using current role settings and login metadata."""
        if not self.enabled or user.is_admin or getattr(user, "is_owner", False):
            return True
        path = path or "lovelace"
        assigned = self.assigned_roles(user)
        return any(
            path in self.roles.get(role, []) or "*" in self.roles.get(role, [])
            for role in assigned
        )

    def allows_panel(self, user, path, panel):
        """Dashboard-only roles expose assigned dashboards and the access profile."""
        if panel.get("component_name") == "lovelace":
            return self.allows(user, path)
        if path in {"oidc-my-access", "profile", "notfound"}:
            return True
        if not self.enabled or getattr(user, "is_owner", False):
            return True
        scopes = [
            self.scopes.get(role, "dashboard_only")
            for role in self.assigned_roles(user)
            if role in self.roles
        ]
        return any(scope in {"read_only", "user", "admin"} for scope in scopes) or (
            user.is_admin and not scopes
        )

    def filter_panels(self, user, panels):
        """Hide unauthorized panels while retaining HA's default routing anchors."""
        visible = {
            key: value
            for key, value in panels.items()
            if self.allows_panel(user, key, value)
        }
        fallback = next(
            (
                panel
                for panel in visible.values()
                if panel.get("component_name") == "lovelace"
            ),
            visible.get("oidc-my-access"),
        )
        if fallback is not None:
            # The HA router resolves default user/system preferences through
            # home (new HA) or lovelace (older HA). Removing both can make
            # getDefaultPanel return undefined and crash beforeRender.
            # Hidden aliases point at an existing allowed route. They do not
            # grant access to the original home/lovelace dashboard APIs.
            for key in ("home", "lovelace"):
                if key not in visible:
                    visible[key] = {**fallback, "title": None, "show_in_sidebar": False}
        return visible

    def assigned_roles(self, user):
        """Resolve direct and current OIDC group assignments."""
        assigned = set(self.users.get(user.id, []))
        groups = self.groups_for_user(user)
        assigned.update(
            role
            for role, names in self.oidc_groups.items()
            if groups.intersection(names)
        )
        return assigned


class FilteredConnection:
    """Delegate a connection while filtering only the requested response."""

    def __init__(self, connection, message_id, transform):
        self._connection = connection
        self._message_id = message_id
        self._transform = transform

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def send_result(self, message_id, result=None):
        """Filter a matching successful response."""
        if message_id == self._message_id:
            result = self._transform(result)
        self._connection.send_result(message_id, result)

    def send_message(self, message):
        """Filter a matching raw result message."""
        if (
            isinstance(message, dict)
            and message.get("id") == self._message_id
            and message.get("type") == "result"
            and message.get("success")
        ):
            message = {**message, "result": self._transform(message["result"])}
        self._connection.send_message(message)


def wrap_handler(command, original, policy):
    """Wrap HA's synchronous dispatchers (including async_response wrappers)."""

    def handler(hass, connection, message):
        user = connection.user
        if command.startswith("lovelace/config"):
            if not policy.allows(user, message.get("url_path")):
                connection.send_error(
                    message["id"], "unauthorized", "Dashboard access denied"
                )
                return None
        elif command == "get_panels":
            connection = FilteredConnection(
                connection,
                message["id"],
                lambda panels: policy.filter_panels(user, panels),
            )
        elif command == "lovelace/dashboards/list":
            connection = FilteredConnection(
                connection,
                message["id"],
                lambda items: [
                    item for item in items if policy.allows(user, item["url_path"])
                ],
            )
        return original(hass, connection, message)

    return handler

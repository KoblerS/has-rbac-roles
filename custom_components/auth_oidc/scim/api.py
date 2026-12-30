"""Bearer-authenticated SCIM HTTP endpoints, independent of HA login tokens."""

import hashlib
import hmac
import json

from aiohttp import web
from homeassistant.components.http import HomeAssistantView

from .model import (
    BASE_PATH,
    ERROR_SCHEMA,
    GROUP_SCHEMA,
    USER_SCHEMA,
    SCIMError,
    list_response,
)


def resource(item, kind):
    """Serialize a stored resource with SCIM metadata."""
    return {
        **item["attributes"],
        "schemas": [USER_SCHEMA if kind == "Users" else GROUP_SCHEMA],
        "id": item["id"],
        "meta": {
            "resourceType": kind[:-1],
            "created": item["created"],
            "lastModified": item["modified"],
            "location": f"{BASE_PATH}/{kind}/{item['id']}",
        },
    }


def discovery(name):
    """Advertise the implemented protocol subset without claiming full support."""
    types = [
        {
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:ResourceType"],
            "id": kind[:-1],
            "name": kind[:-1],
            "endpoint": f"/{kind}",
            "schema": schema,
        }
        for kind, schema in [("Users", USER_SCHEMA), ("Groups", GROUP_SCHEMA)]
    ]
    schemas = [
        {
            "id": schema,
            "name": kind,
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:Schema"],
            "attributes": attributes,
        }
        for kind, schema, attributes in [
            (
                "User",
                USER_SCHEMA,
                [
                    {
                        "name": field,
                        "type": typ,
                        "multiValued": multi,
                        "required": required,
                        "mutability": "immutable"
                        if field == "externalId"
                        else "readWrite",
                        "returned": "default",
                        "uniqueness": "server" if field == "userName" else "none",
                    }
                    for field, typ, multi, required in [
                        ("userName", "string", False, True),
                        ("externalId", "string", False, True),
                        ("active", "boolean", False, False),
                        ("displayName", "string", False, False),
                    ]
                ],
            ),
            (
                "Group",
                GROUP_SCHEMA,
                [
                    {
                        "name": "displayName",
                        "type": "string",
                        "multiValued": False,
                        "required": True,
                    },
                    {
                        "name": "members",
                        "type": "complex",
                        "multiValued": True,
                        "required": False,
                        "subAttributes": [
                            {
                                "name": "value",
                                "type": "string",
                                "multiValued": False,
                                "required": True,
                            }
                        ],
                    },
                ],
            ),
        ]
    ]
    schemas[0]["attributes"].extend(
        [
            {
                "name": "name",
                "type": "complex",
                "multiValued": False,
                "required": False,
                "subAttributes": [
                    {
                        "name": field,
                        "type": "string",
                        "multiValued": False,
                        "required": False,
                    }
                    for field in [
                        "formatted",
                        "givenName",
                        "familyName",
                        "middleName",
                        "honorificPrefix",
                        "honorificSuffix",
                    ]
                ],
            },
            {
                "name": "emails",
                "type": "complex",
                "multiValued": True,
                "required": False,
                "subAttributes": [
                    {
                        "name": "value",
                        "type": "string",
                        "multiValued": False,
                        "required": True,
                    },
                    {
                        "name": "type",
                        "type": "string",
                        "multiValued": False,
                        "required": False,
                    },
                    {
                        "name": "primary",
                        "type": "boolean",
                        "multiValued": False,
                        "required": False,
                    },
                ],
            },
        ]
    )
    schemas[1]["attributes"].append(
        {
            "name": "externalId",
            "type": "string",
            "multiValued": False,
            "required": False,
        }
    )
    if name == "ResourceTypes":
        return list_response(types, {})
    if name.startswith("ResourceTypes/"):
        return next(
            (item for item in types if item["id"] == name.split("/", 1)[1]), None
        )
    if name == "Schemas":
        return list_response(schemas, {})
    if name.startswith("Schemas/"):
        return next(
            (item for item in schemas if item["id"] == name.split("/", 1)[1]), None
        )
    if name == "ServiceProviderConfig":
        return {
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:ServiceProviderConfig"],
            "patch": {"supported": True},
            "bulk": {"supported": False, "maxOperations": 0, "maxPayloadSize": 0},
            "filter": {"supported": True, "maxResults": 200},
            "changePassword": {"supported": False},
            "sort": {"supported": False},
            "etag": {"supported": False},
            "authenticationSchemes": [
                {
                    "type": "oauthbearertoken",
                    "name": "Bearer token",
                    "description": "Dedicated SCIM provisioning token",
                    "primary": True,
                }
            ],
        }
    return None


class SCIMView(HomeAssistantView):
    """One route family; every request checks current enabled state and token."""

    url = BASE_PATH + "/{tail:.*}"
    name = "auth_oidc:scim"
    requires_auth = False

    def __init__(self, store):
        self.store = store

    # Each supported SCIM method returns its protocol response directly.
    # pylint: disable-next=too-many-return-statements
    async def _handle(self, request):
        settings = self.store.entry.options.get("scim", {})
        authorization = request.headers.get("Authorization", "")
        token = authorization[7:] if authorization.startswith("Bearer ") else ""
        if (
            not settings.get("enabled")
            or not token
            or not hmac.compare_digest(
                hashlib.sha256(token.encode()).hexdigest(),
                settings.get("token_hash", ""),
            )
        ):
            raise SCIMError(401, "Invalid provisioning credentials")
        tail = request.match_info["tail"].rstrip("/")
        if request.method == "GET" and (document := discovery(tail)) is not None:
            return document, 200
        parts = tail.split("/")
        kind = parts[0]
        if kind not in {"Users", "Groups"} or len(parts) > 2:
            raise SCIMError(404, "Endpoint not found")
        identifier = parts[1] if len(parts) == 2 else None
        method = request.method
        if identifier == ".search" and method == "POST":
            parameters = await request.json()
            return list_response(
                [resource(item, kind) for item in self.store.records(kind)], parameters
            ), 200
        if method == "GET":
            if identifier:
                return resource(self.store.get(kind, identifier), kind), 200
            return list_response(
                [resource(item, kind) for item in self.store.records(kind)],
                request.query,
            ), 200
        if method == "POST" and identifier is None:
            return resource(
                await self.store.create(kind, await request.json()), kind
            ), 201
        if method in {"PUT", "PATCH"} and identifier:
            return resource(
                await self.store.update(
                    kind, identifier, await request.json(), patch=method == "PATCH"
                ),
                kind,
            ), 200
        if method == "DELETE" and identifier:
            await self.store.delete(kind, identifier)
            return None, 204
        raise SCIMError(405, "Method not supported")

    async def _response(self, request, **_kwargs):
        try:
            body, status = await self._handle(request)
        except (json.JSONDecodeError, TypeError, ValueError):
            body, status = (
                {
                    "schemas": [ERROR_SCHEMA],
                    "status": "400",
                    "detail": "Invalid JSON or parameters",
                },
                400,
            )
        except SCIMError as error:
            status = error.status
            body = {
                "schemas": [ERROR_SCHEMA],
                "status": str(status),
                "detail": error.detail,
            }
            if error.kind:
                body["scimType"] = error.kind
        if status == 204:
            return web.Response(status=204)
        headers = {"WWW-Authenticate": "Bearer"} if status == 401 else {}
        if status == 201 and body is not None:
            headers["Location"] = body["meta"]["location"]
        return web.json_response(
            body, status=status, content_type="application/scim+json", headers=headers
        )

    get = _response
    post = _response
    put = _response
    patch = _response
    delete = _response

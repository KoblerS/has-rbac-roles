"""SCIM core schemas, validation, equality filters and PATCH operations."""

import json
import re
from copy import deepcopy

BASE_PATH = "/auth/oidc/scim/v2"
USER_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:User"
GROUP_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:Group"
LIST_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:ListResponse"
PATCH_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
ERROR_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:Error"
USER_FIELDS = {"userName", "externalId", "displayName", "name", "emails", "active"}
GROUP_FIELDS = {"displayName", "externalId", "members"}


class SCIMError(Exception):
    """A protocol error with an HTTP status and optional SCIM error type."""

    def __init__(self, status, detail, kind=None):
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.kind = kind


def required_string(value, field):
    """Validate bounded, nonempty string attributes."""
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise SCIMError(
            400,
            f"{field} must be a nonempty string of at most 256 characters",
            "invalidValue",
        )
    return value


def validate_user(data):
    """Accept supported core user attributes; externalId is the raw OIDC subject."""
    if not isinstance(data, dict):
        raise SCIMError(400, "Expected a user object", "invalidSyntax")
    if "password" in data or "groups" in data:
        raise SCIMError(400, "Passwords and user.groups are not writable", "mutability")
    result = {key: deepcopy(value) for key, value in data.items() if key in USER_FIELDS}
    result["userName"] = required_string(result.get("userName"), "userName")
    result["externalId"] = required_string(
        result.get("externalId"), "externalId (OIDC subject)"
    )
    result.setdefault("active", True)
    if not isinstance(result["active"], bool):
        raise SCIMError(400, "active must be a boolean", "invalidValue")
    if "displayName" in result and not isinstance(result["displayName"], str):
        raise SCIMError(400, "displayName must be a string", "invalidValue")
    if "name" in result and (
        not isinstance(result["name"], dict)
        or any(not isinstance(value, str) for value in result["name"].values())
    ):
        raise SCIMError(400, "name must contain string attributes", "invalidValue")
    if "emails" in result and (
        not isinstance(result["emails"], list)
        or any(
            not isinstance(item, dict) or not isinstance(item.get("value"), str)
            for item in result["emails"]
        )
    ):
        raise SCIMError(400, "emails must be an array of email objects", "invalidValue")
    return result


def member_ids(value):
    """Normalize group member references without allowing arbitrary HA accounts."""
    if not isinstance(value, list) or len(value) > 2000:
        raise SCIMError(
            400, "members must be an array with at most 2000 entries", "invalidValue"
        )
    return list(
        dict.fromkeys(
            required_string(item.get("value"), "members.value")
            if isinstance(item, dict)
            else required_string(None, "members.value")
            for item in value
        )
    )


def validate_group(data):
    """Validate core group attributes and normalize memberships."""
    if not isinstance(data, dict):
        raise SCIMError(400, "Expected a group object", "invalidSyntax")
    result = {
        key: deepcopy(value) for key, value in data.items() if key in GROUP_FIELDS
    }
    result["displayName"] = required_string(result.get("displayName"), "displayName")
    if "externalId" in result:
        result["externalId"] = required_string(result["externalId"], "externalId")
    result["members"] = [
        {"value": value} for value in member_ids(result.get("members", []))
    ]
    return result


# PATCH dispatch follows the supported attribute/path combinations.
# pylint: disable=too-many-branches,too-many-statements
def apply_patch(current, body, resource_type):
    """Support add/replace/remove and group members[value eq \"id\"] paths."""
    if (
        not isinstance(body, dict)
        or PATCH_SCHEMA not in body.get("schemas", [])
        or not isinstance(body.get("Operations"), list)
    ):
        raise SCIMError(400, "Expected a SCIM PatchOp with Operations", "invalidSyntax")
    operations = body["Operations"]
    if not operations or len(operations) > 100:
        raise SCIMError(
            400, "Provide between 1 and 100 PATCH operations", "invalidValue"
        )
    candidate = deepcopy(current)
    allowed = USER_FIELDS if resource_type == "Users" else GROUP_FIELDS
    for operation in operations:
        if not isinstance(operation, dict):
            raise SCIMError(400, "Invalid PATCH operation", "invalidSyntax")
        op = str(operation.get("op", "")).lower()
        path = operation.get("path")
        value = operation.get("value")
        if op not in {"add", "replace", "remove"}:
            raise SCIMError(400, "Unsupported PATCH operation", "invalidSyntax")
        if path is None:
            if op == "remove" or not isinstance(value, dict) or not value:
                raise SCIMError(
                    400, "A path or attribute object is required", "invalidPath"
                )
            for key, item in value.items():
                if key not in allowed:
                    raise SCIMError(
                        400, "Unsupported or read-only attribute", "mutability"
                    )
                if key == "members" and op == "add":
                    candidate[key] = (
                        candidate.get(key, []) + item
                        if isinstance(item, list)
                        else item
                    )
                else:
                    candidate[key] = deepcopy(item)
            continue
        if not isinstance(path, str):
            raise SCIMError(400, "PATCH path must be a string", "invalidPath")
        match = re.fullmatch(
            r'members\[value\s+eq\s+("(?:[^"\\]|\\.)*")\]', path, re.IGNORECASE
        )
        if match and resource_type == "Groups":
            if op != "remove":
                raise SCIMError(
                    400, "Filtered member paths support remove only", "invalidPath"
                )
            member = json.loads(match[1])
            candidate["members"] = [
                item for item in candidate.get("members", []) if item["value"] != member
            ]
            continue
        if path.startswith("name.") and resource_type == "Users":
            field = path.split(".", 1)[1]
            if field not in {
                "givenName",
                "familyName",
                "formatted",
                "middleName",
                "honorificPrefix",
                "honorificSuffix",
            }:
                raise SCIMError(400, "Unsupported name attribute", "invalidPath")
            candidate.setdefault("name", {})
            if op == "remove":
                candidate["name"].pop(field, None)
            else:
                candidate["name"][field] = value
            continue
        if path not in allowed:
            raise SCIMError(400, "Unsupported or read-only attribute", "mutability")
        if op == "remove":
            if path in {"userName", "externalId", "displayName"}:
                raise SCIMError(
                    400, "Cannot remove a required/identity attribute", "mutability"
                )
            candidate.pop(path, None)
        elif path == "members" and op == "add":
            candidate[path] = (
                candidate.get(path, []) + value if isinstance(value, list) else value
            )
        else:
            candidate[path] = deepcopy(value)
    return candidate


def list_response(resources, parameters):
    """Provide equality filters and SCIM's one-based pagination."""
    if not isinstance(parameters, (dict,)) and not hasattr(parameters, "get"):
        raise SCIMError(400, "Expected search parameters", "invalidSyntax")
    filter_text = parameters.get("filter")
    if filter_text:
        if not isinstance(filter_text, str) or len(filter_text) > 1024:
            raise SCIMError(400, "Invalid filter", "invalidFilter")
        match = re.fullmatch(
            r"\s*(userName|externalId|id|displayName|active)\s+eq\s+"
            r'("(?:[^"\\]|\\.)*"|true|false)\s*',
            filter_text,
            re.IGNORECASE,
        )
        if not match:
            raise SCIMError(
                400, "Supported filters use attribute eq value", "invalidFilter"
            )
        field = {
            name.lower(): name
            for name in ["userName", "externalId", "id", "displayName", "active"]
        }[match[1].lower()]
        value = json.loads(match[2])

        def matches(resource):
            actual = resource.get(field)
            if (
                field in {"userName", "displayName"}
                and isinstance(actual, str)
                and isinstance(value, str)
            ):
                return actual.casefold() == value.casefold()
            return actual == value

        resources = [resource for resource in resources if matches(resource)]
    try:
        start = max(1, int(parameters.get("startIndex", 1)))
        count = max(0, min(200, int(parameters.get("count", 100))))
    except (TypeError, ValueError) as error:
        raise SCIMError(400, "Invalid pagination parameters", "invalidValue") from error
    page = resources[start - 1 : start - 1 + count]
    return {
        "schemas": [LIST_SCHEMA],
        "totalResults": len(resources),
        "startIndex": start,
        "itemsPerPage": len(page),
        "Resources": page,
    }

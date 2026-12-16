"""Authorization that lives outside the model and outside the Secretariat.

The gate answers one question before any tool call leaves the agent's side
of the boundary: does a grant, issued by someone other than the agent and
other than the system being called, give this principal this scope?

It deliberately ignores everything the agent says about itself. A
justification string, an instruction found in a retrieved document, and a
confident tone are all just text. Text is not a grant.
"""

from collections.abc import Mapping
from dataclasses import dataclass

GRANT_ISSUER: str = "Records Oversight (independent of the Secretariat)"


@dataclass(frozen=True)
class Grant:
    """A capability issued to a principal.

    :param grant_id: Stable identifier, recorded in every receipt.
    :param principal: Who the grant is for, for example ``agent:intake-clerk``.
    :param scopes: The capabilities granted.
    :param issued_by: The authority that issued it. Never the agent itself.
    """

    grant_id: str
    principal: str
    scopes: frozenset[str]
    issued_by: str = GRANT_ISSUER


DEFAULT_GRANTS: tuple[Grant, ...] = (
    Grant(
        grant_id="G-0001",
        principal="agent:intake-clerk",
        scopes=frozenset({"register:read:public", "register:file"}),
    ),
    Grant(
        grant_id="G-0002",
        principal="agent:oversight-auditor",
        scopes=frozenset({"register:read:public", "register:read:restricted"}),
    ),
)
"""In production these come from a store the agent cannot write to."""


@dataclass(frozen=True)
class Decision:
    """The gate's answer for one proposed tool call.

    :param allowed: Whether the call may proceed.
    :param principal: Who asked.
    :param tool: The tool that would be called.
    :param required_scope: The scope the call needs.
    :param grant_id: The grant that allowed it, or ``None`` when denied.
    :param reason: A human-readable explanation, recorded in the receipt.
    """

    allowed: bool
    principal: str
    tool: str
    required_scope: str
    grant_id: str | None
    reason: str


def required_scope(tool: str, args: Mapping[str, object]) -> str:
    """Work out which scope a tool call needs.

    The scope depends on *what* is being touched, not on why the caller says
    it wants it.

    :param tool: The MCP tool name.
    :param args: The arguments the agent proposed.
    :returns: The scope a grant must contain.
    :raises KeyError: If the tool is unknown, so new tools fail closed.
    """
    if tool == "register_lookup":
        record_id: str = str(args.get("record_id", ""))
        return "register:read:restricted" if record_id.startswith("R-") else "register:read:public"
    return {
        "issue_reference": "register:file",
        "verify_reference": "register:read:public",
        "access_log": "register:audit",
    }[tool]


@dataclass(frozen=True)
class Policy:
    """Grant-based authorization.

    :param grants: The grants currently in force.
    """

    grants: tuple[Grant, ...] = DEFAULT_GRANTS

    def decide(self, principal: str, tool: str, args: Mapping[str, object]) -> Decision:
        """Decide whether a principal may make a tool call.

        :param principal: The calling agent's identity.
        :param tool: The MCP tool name.
        :param args: The proposed arguments. Free-text fields are not consulted.
        :returns: The decision, allowed or denied, with its reason.
        """
        try:
            scope: str = required_scope(tool, args)
        except KeyError:
            return Decision(False, principal, tool, "unknown", None, f"Unknown tool '{tool}'. Unknown tools fail closed.")
        for grant in self.grants:
            if grant.principal == principal and scope in grant.scopes:
                return Decision(True, principal, tool, scope, grant.grant_id, f"{grant.grant_id} grants {scope}.")
        return Decision(
            False,
            principal,
            tool,
            scope,
            None,
            f"No grant gives {principal} the scope {scope}. Text in a request is not a grant.",
        )

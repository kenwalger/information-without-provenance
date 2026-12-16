"""Live demo for "Information Without Provenance Is Just Gossip".

An agent is pointed at the Vernholt Secretariat, a deliberately dysfunctional
records system exposed as an MCP server. The demo contrasts what the system
*says* happened with what can actually be *established*, using three patterns:

* an authorization gate that lives outside the model and outside the system
  under investigation,
* explicit, typed absence instead of an undifferentiated ``None``,
* tamper-evident receipts (``sovereign-sdk-ledger``) anchored outside the
  custody of anyone with a motive to change them.

Every run is deterministic: a fixed clock and a scripted agent mean the same
failures happen on cue, and every hash is identical from run to run.
"""

__version__ = "0.1.0"

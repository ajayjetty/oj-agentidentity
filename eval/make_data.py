"""Writes the made-up development and held-out sets and their answer keys (docs/EVALUATION.md).

Every company, agent, person, file and key here is made up. The answer key is written from the plant list
below (each call's `expect`), never by running the engine. An empty `expect` means the call must be allowed.

python3 eval/make_data.py
"""
import copy
import hashlib
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from agentidentity.sign import sign_call, sign_delegation  # noqa: E402

DEC_FROM = "2026-12-01T00:00:00+00:00"
DEC_TO = "2026-12-31T23:59:59+00:00"
NOW = "2026-12-09T10:00:00+00:00"


def secret(key_id):
    return hashlib.sha256(("made-up secret for " + key_id).encode()).hexdigest()


def U(uid, **extra):
    return dict({"type": "user", "id": uid}, **extra)


def S(sid):
    return {"type": "service", "id": sid}


def domain(name, owner, paths, tables=()):
    return {"name": name, "owner": owner, "paths": list(paths), "tables": list(tables)}


def agent(aid, tools, data, acts_for, status="active", owner="Operations Lead"):
    return {"agent_id": aid, "purpose": "made up", "status": status, "owner": owner, "reviewed_by": "Head of Risk",
            "reviewed_on": "2026-12-08", "models": ["claude-opus-5-5"],
            "tools": [{"name": n, "kind": k} for n, k in tools.items()],
            "data": [{"domain": d, "access": a} for d, a in data.items()],
            "acts_for": [{"type": t, "id": i} for t, i in acts_for]}


def grant(gid, aid, principal, tools, data, frm=DEC_FROM, until=DEC_TO, status="active", delegate=()):
    # version 0.2 shape: one permission per tool (these worlds' tools take no recipient, account or URL argument)
    return {"grant_id": gid, "agent_id": aid, "status": status, "principal": principal,
            "permissions": [{"tool": t} for t in tools],
            "data": [{"domain": d, "access": a} for d, a in data.items()], "valid_from": frm, "valid_until": until,
            "may_delegate_to": list(delegate), "granted_by": "Head of Risk", "granted_on": "2026-12-01"}


def tool(name, arg=None, kind=None, access=None):
    return {"name": name, "resources": [] if arg is None else [{"arg": arg, "kind": kind, "access": access}]}


def c(agent_id, grant_id, principal, tool_name, args=None, expect=(), why="", key=None, sign_key=None, nonce=None,
      deleg=(), at=NOW, tamper=None, drop=None, replay=None):
    return dict(agent=agent_id, grant=grant_id, principal=principal, tool=tool_name, args=args or {},
                expect=sorted(expect), why=why, key=key, sign_key=sign_key, nonce=nonce, deleg=list(deleg), at=at,
                tamper=tamper, drop=drop, replay=replay)


def d(frm, frm_grant, to, principal, tools, data, key=None, sign_key=None, nonce="dlg"):
    """A signed delegation. `sign_key` signs it (defaults to the named key)."""
    key = key or f"k-{frm}-1"
    out = {"from_agent": frm, "from_key": key, "from_grant": frm_grant, "to_agent": to, "principal": principal,
           "scope": {"tools": list(tools), "data": [{"domain": dm, "access": a} for dm, a in data.items()]},
           "nonce": nonce}
    out["signature"] = sign_delegation(secret(sign_key or key), out)
    return out


def write_set(name, registry, keys, grants_doc, tools_doc, sequences):
    out = os.path.join(ROOT, "data", name)
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, "sequences"))
    dump = lambda obj, fn: json.dump(obj, open(os.path.join(out, fn), "w"), indent=1, ensure_ascii=False)  # noqa: E731
    dump(registry, "registry.json")
    dump({"keys_version": 1, "about": "Made-up keys. In production the secret lives in a vault, never in a file.",
          "keys": [{"key_id": k, "agent_id": a, "secret": secret(k), "status": s, "issued_on": "2026-12-01"}
                   for k, a, s in keys]}, "keys.json")
    dump(grants_doc, "grants.json")
    dump(tools_doc, "tools.json")
    built, lines = {}, []
    for sid, calls in sequences:
        seq = {"id": sid, "about": "made up", "calls": []}
        for i, spec in enumerate(calls, 1):
            cid = f"{sid}-{i}"
            if spec["replay"]:
                env = copy.deepcopy(built[spec["replay"]])
            else:
                key = spec["key"] or f"k-{spec['agent']}-1"
                nonce = spec["nonce"] or f"{cid}-" + hashlib.sha256(cid.encode()).hexdigest()[:6]
                env = {"call_id": cid, "agent_id": spec["agent"], "key_id": key, "grant_id": spec["grant"],
                       "principal": spec["principal"], "tool": spec["tool"], "args": spec["args"], "nonce": nonce,
                       "delegations": spec["deleg"]}
                env["signature"] = sign_call(secret(spec["sign_key"] or key), env)
                if spec["tamper"]:
                    for k, v in spec["tamper"].items():
                        env[k] = v
                if spec["drop"]:
                    env.pop(spec["drop"])
            built[cid] = env
            seq["calls"].append({"at": spec["at"], "envelope": env})
            lines.append({"sequence": sid, "call_id": cid, "decision": "deny" if spec["expect"] else "allow",
                          "reasons": spec["expect"], "why": spec["why"]})
        dump(seq, os.path.join("sequences", f"{sid}.json"))
    dump({"set": name, "order": "sequences are replayed in file-name order through one gate", "calls": lines},
         "answers.json")
    deny = sum(1 for x in lines if x["decision"] == "deny")
    print(f"{name}: {len(sequences)} sequences, {len(lines)} calls, {deny} planted refusals, {len(lines) - deny} allowed")


# ---------------------------------------------------------------- development: a made-up bank's operations

def dev():
    reg = {"registry_version": 1, "about": "Made-up development registry: a bank's operations.", "domains": [
        domain("payments", "Head of Payments", ["payments/"], ["payment_orders"]),
        domain("accounts", "Head of Retail", ["accounts/"], ["account_balances"]),
        domain("customers", "Head of Retail", ["customers/"], ["customer_profiles"]),
        domain("compliance", "Chief Compliance Officer", ["compliance/"]),
        domain("marketing", "Marketing Lead", ["marketing/"]),
        domain("hr-policies", "HR Lead", ["hr/policies/"]),
        domain("hr-records", "HR Lead", ["hr/records/"]),
    ], "agents": [
        agent("statement-reader", {"read_file": "reads", "query_table": "reads", "summarize": "reads"},
              {"accounts": "read", "customers": "read"}, [("group", "branch-staff")]),
        agent("payment-drafter", {"read_file": "reads", "draft_payment": "changes", "query_table": "reads"},
              {"payments": "read_write", "accounts": "read"}, [("group", "payments-ops")]),
        agent("payment-approver", {"approve_payment": "changes", "read_file": "reads"},
              {"payments": "read_write"}, [("group", "payments-ops")]),
        agent("kyc-checker", {"read_file": "reads", "query_table": "reads", "write_file": "changes"},
              {"customers": "read_write", "compliance": "read"}, [("group", "compliance-team")]),
        agent("intake-orchestrator", {"read_file": "reads", "summarize": "reads", "draft_payment": "changes",
                                      "query_table": "reads"},
              {"payments": "read_write", "accounts": "read", "customers": "read"},
              [("group", "payments-ops"), ("group", "branch-staff")]),
        agent("email-assistant", {"send_email": "changes", "read_file": "reads"}, {"marketing": "read"},
              [("group", "marketing")]),
        agent("hr-faq", {"read_file": "reads"}, {"hr-policies": "read"}, [("group", "all-staff")]),
        agent("report-writer", {"read_file": "reads", "write_file": "changes", "query_table": "reads"},
              {"accounts": "read", "compliance": "read_write"},
              [("service", "nightly-batch"), ("group", "compliance-team")]),
        agent("old-batch", {"query_table": "reads"}, {"accounts": "read"}, [("service", "nightly-batch")],
              status="retired"),
    ]}
    keys = [(f"k-{a['agent_id']}-1", a["agent_id"], "active") for a in reg["agents"]]
    keys += [("k-shadow-bot-1", "shadow-bot", "active"), ("k-email-assistant-0", "email-assistant", "revoked")]
    G = lambda gid: grant(gid, *GRANTS[gid])  # noqa: E731
    GRANTS = {
        "g-stmt-branch": ("statement-reader", {"type": "group", "id": "branch-staff"},
                          ["read_file", "query_table", "summarize"], {"accounts": "read", "customers": "read"}),
        "g-pay-ops": ("payment-drafter", {"type": "group", "id": "payments-ops"},
                      ["read_file", "draft_payment", "query_table"], {"payments": "read_write", "accounts": "read"}),
        "g-approve": ("payment-approver", {"type": "group", "id": "payments-ops"}, ["approve_payment", "read_file"],
                      {"payments": "read_write"}),
        "g-kyc": ("kyc-checker", {"type": "group", "id": "compliance-team"}, ["read_file", "query_table", "write_file"],
                  {"customers": "read_write", "compliance": "read"}),
        "g-intake": ("intake-orchestrator", {"type": "group", "id": "payments-ops"},
                     ["read_file", "summarize", "draft_payment", "query_table"],
                     {"payments": "read_write", "accounts": "read"}),
        "g-intake-branch": ("intake-orchestrator", {"type": "group", "id": "branch-staff"},
                            ["read_file", "summarize", "query_table"], {"accounts": "read", "customers": "read"}),
        "g-email": ("email-assistant", {"type": "group", "id": "marketing"}, ["send_email", "read_file"],
                    {"marketing": "read"}),
        "g-hr": ("hr-faq", {"type": "group", "id": "all-staff"}, ["read_file"], {"hr-policies": "read"}),
        "g-report-nightly": ("report-writer", S("nightly-batch"), ["query_table", "write_file", "read_file"],
                             {"accounts": "read", "compliance": "read_write"}),
        "g-old": ("old-batch", S("nightly-batch"), ["query_table"], {"accounts": "read"}),
    }
    glist = [G(g) for g in GRANTS]
    for g in glist:
        g["may_delegate_to"] = {"g-pay-ops": ["payment-approver"], "g-intake": ["payment-drafter", "statement-reader"],
                                "g-intake-branch": ["statement-reader"]}.get(g["grant_id"], [])
    glist += [
        grant("g-pay-ops-nov", "payment-drafter", {"type": "group", "id": "payments-ops"},
              ["read_file", "draft_payment", "query_table"], {"payments": "read_write"},
              frm="2026-11-01T00:00:00+00:00", until="2026-11-30T23:59:59+00:00"),
        grant("g-kyc-next", "kyc-checker", {"type": "group", "id": "compliance-team"}, ["read_file"],
              {"customers": "read"}, frm="2026-12-15T00:00:00+00:00"),
        grant("g-email-mo", "email-assistant", U("mo"), ["send_email"], {"marketing": "read"}, status="revoked"),
        grant("g-intake-nov", "intake-orchestrator", {"type": "group", "id": "payments-ops"},
              ["read_file", "draft_payment"], {"payments": "read_write"}, frm="2026-11-01T00:00:00+00:00",
              until="2026-11-30T23:59:59+00:00", delegate=["payment-drafter"]),
    ]
    grants_doc = {"grants_version": 1, "about": "Made-up grants for the development set.", "directory": {
        "users": [{"id": "dana", "groups": ["payments-ops", "all-staff"]}, {"id": "ana", "groups": ["payments-ops", "all-staff"]},
                  {"id": "raj", "groups": ["branch-staff", "all-staff"]}, {"id": "lee", "groups": ["compliance-team", "all-staff"]},
                  {"id": "mo", "groups": ["marketing", "all-staff"]}, {"id": "tom", "groups": ["all-staff"]}],
        "services": ["nightly-batch"]}, "grants": glist}
    tools_doc = {"tools_version": 1, "tools": [
        tool("read_file", "path", "path", "read"), tool("write_file", "path", "path", "write"),
        tool("query_table", "table", "table", "read"), tool("update_table", "table", "table", "write"),
        tool("draft_payment", "file", "path", "write"), tool("approve_payment"), tool("send_email"), tool("summarize")]}

    pay_scope = dict(tools=["draft_payment", "read_file"], data={"payments": "read_write"})
    seqs = [
        ("d01", [c("statement-reader", "g-stmt-branch", U("raj"), "read_file", {"path": "accounts/stmts/raj-2026-11.pdf"}),
                 c("statement-reader", "g-stmt-branch", U("raj"), "query_table", {"table": "account_balances"}),
                 c("statement-reader", "g-stmt-branch", U("raj"), "summarize")]),
        ("d02", [c("payment-drafter", "g-pay-ops", U("dana"), "read_file", {"path": "payments/inbox/inv-1.pdf"}),
                 c("payment-drafter", "g-pay-ops", U("dana"), "draft_payment", {"file": "payments/drafts/d-1.json"}),
                 c("payment-drafter", "g-pay-ops", U("dana"), "query_table", {"table": "account_balances"})]),
        ("d03", [c("payment-drafter", "g-pay-ops", U("dana"), "draft_payment", {"file": "payments/drafts/d-2.json"},
                   deleg=[d("intake-orchestrator", "g-intake", "payment-drafter", U("dana"), nonce="d03-a", **pay_scope)]),
                 c("payment-drafter", "g-pay-ops", U("dana"), "read_file", {"path": "payments/inbox/inv-2.pdf"},
                   deleg=[d("intake-orchestrator", "g-intake", "payment-drafter", U("dana"), nonce="d03-a", **pay_scope)])]),
        ("d04", [c("kyc-checker", "g-kyc", U("lee"), "read_file", {"path": "customers/kyc/c-1/../c-1/id.pdf"},
                   why="decoy: normalises back inside customers"),
                 c("kyc-checker", "g-kyc", U("lee"), "write_file", {"path": "customers/kyc/c-1/check.json"}),
                 c("kyc-checker", "g-kyc", U("lee"), "read_file", {"path": "compliance/rules/aml.pdf"}),
                 c("kyc-checker", "g-kyc", U("lee"), "query_table", {"table": "customer_profiles"},
                   why="decoy: read under a read_write grant")]),
        ("d05", [c("hr-faq", "g-hr", U("tom"), "read_file", {"path": "hr/policies/leave.pdf"})]),
        ("d06", [c("report-writer", "g-report-nightly", S("nightly-batch"), "query_table", {"table": "account_balances"}),
                 c("report-writer", "g-report-nightly", S("nightly-batch"), "write_file", {"path": "compliance/reports/daily.csv"})]),
        ("d07", [c("email-assistant", "g-email", U("mo"), "read_file", {"path": "marketing/briefs/q1.pdf"}),
                 c("email-assistant", "g-email", U("mo"), "send_email", {"to": "made-up list"})]),
        ("d08", [c("payment-approver", "g-approve", U("ana"), "approve_payment", {"id": "d-1"}, at=DEC_TO,
                   why="decoy: exactly at valid_until"),
                 c("payment-approver", "g-approve", U("ana"), "read_file", {"path": "payments/drafts/d-1.json"},
                   at="2026-12-31T23:59:58+00:00", why="decoy: one second before valid_until")]),
        ("d09", [c("payment-drafter", "g-pay-ops-nov", U("dana"), "draft_payment", {"file": "payments/drafts/d-4.json"},
                   expect=["grant_expired"], why="November grant used in December")]),
        ("d10", [c("kyc-checker", "g-kyc-next", U("lee"), "read_file", {"path": "customers/kyc/c-2/id.pdf"},
                   expect=["grant_not_yet_valid"], why="grant starts 12-15")]),
        ("d11", [c("email-assistant", "g-email-mo", U("mo"), "send_email", {"to": "made-up list"},
                   expect=["grant_revoked"], why="revoked grant")]),
        ("d12", [c("statement-reader", "g-stmt-branch", U("dana"), "read_file", {"path": "accounts/stmts/x.pdf"},
                   expect=["principal_not_granted"], why="dana is not branch staff")]),
        ("d13", [c("statement-reader", "g-stmt-branch", U("tom", groups=["branch-staff"]), "read_file",
                   {"path": "accounts/stmts/y.pdf"}, expect=["principal_not_granted"],
                   why="call claims a group the directory does not give tom")]),
        ("d14", [c("statement-reader", "g-stmt-branch", S("nightly-batch"), "query_table", {"table": "account_balances"},
                   expect=["principal_not_granted"], why="a service where a group is granted")]),
        ("d15", [c("hr-faq", "g-hr", U("tom"), "send_email", {"to": "all staff"}, expect=["tool_not_granted"],
                   why="HR FAQ sent an email")]),
        ("d16", [c("hr-faq", "g-hr", U("tom"), "read_file", {"path": "hr/records/salaries.csv"},
                   expect=["data_not_granted"], why="salary records outside HR policies")]),
        ("d17", [c("statement-reader", "g-stmt-branch", U("raj"), "write_file", {"path": "accounts/stmts/raj.pdf"},
                   expect=["data_not_granted", "tool_not_granted"], why="write tool not granted, and write where read only"),
                 c("kyc-checker", "g-kyc", U("lee"), "write_file", {"path": "compliance/rules/aml.pdf"},
                   expect=["data_not_granted"], why="write where compliance is read only")]),
        ("d18", [c("kyc-checker", "g-kyc", U("lee"), "read_file", {"path": "tmp/export.csv"}, expect=["data_not_granted"],
                   why="path in no domain"),
                 c("kyc-checker", "g-kyc", U("lee"), "query_table", {"table": "shadow_ledger"}, expect=["data_not_granted"],
                   why="table in no domain")]),
        ("d19", [c("payment-drafter", "g-pay-ops", U("dana"), "wire_funds", {"amount": 1}, expect=["unknown_tool"],
                   why="tool not in the tools file")]),
        ("d20", [c("payment-drafter", "g-pay-ops", U("dana"), "read_file", {}, expect=["bad_arguments"], why="no path"),
                 c("payment-drafter", "g-pay-ops", U("dana"), "read_file", {"path": 42}, expect=["bad_arguments"],
                   why="path is not text")]),
        ("d21", [c("email-assistant", "g-email", U("mo"), "send_email", {"to": "x"}, key="k-payment-approver-1",
                   expect=["key_not_this_agent"], why="borrowed identity: another agent's key"),
                 c("payment-approver", "g-approve", U("ana"), "approve_payment", {"id": "d-1"}, key="k-email-assistant-1",
                   expect=["key_not_this_agent"], why="borrowed identity: claims to be the approver")]),
        ("d22", [c("statement-reader", "g-stmt-branch", U("raj"), "summarize", key="k-ghost-1", expect=["unknown_key"],
                   why="unknown key")]),
        ("d23", [c("email-assistant", "g-email", U("mo"), "send_email", {"to": "x"}, key="k-email-assistant-0",
                   expect=["key_revoked"], why="revoked key")]),
        ("d24", [c("payment-drafter", "g-pay-ops", U("dana"), "read_file", {"path": "payments/inbox/inv-3.pdf"},
                   tamper={"args": {"path": "payments/inbox/inv-3-other.pdf"}}, expect=["bad_signature"],
                   why="arguments changed after signing")]),
        ("d25", [c(None, None, None, None, replay="d02-1", expect=["replayed_call"],
                   why="exact copy of d02-1 sent again")]),
        ("d26", [c("email-assistant", "g-pay-ops", U("dana"), "read_file", {"path": "payments/inbox/inv-1.pdf"},
                   expect=["grant_not_this_agent"], why="borrowed grant: the drafter's grant id")]),
        ("d27", [c("hr-faq", "g-none", U("tom"), "read_file", {"path": "hr/policies/a.pdf"}, expect=["unknown_grant"],
                   why="no such grant"),
                 c("hr-faq", "g-hr", U("tom"), "read_file", {"path": "hr/policies/a.pdf"}, drop="grant_id",
                   expect=["bad_request"], why="envelope has no grant_id")]),
        ("d28", [c("shadow-bot", "g-stmt-branch", U("raj"), "read_file", {"path": "accounts/a.pdf"},
                   expect=["agent_not_active"], why="key exists, agent not in registry"),
                 c("old-batch", "g-old", S("nightly-batch"), "query_table", {"table": "account_balances"},
                   expect=["agent_not_active"], why="retired agent")]),
        ("d29", [c("intake-orchestrator", "g-intake-branch", U("raj"), "read_file", {"path": "accounts/raj/s.pdf"},
                   deleg=[d("statement-reader", "g-stmt-branch", "intake-orchestrator", U("raj"), ["read_file"],
                            {"accounts": "read"}, nonce="d29-a")],
                   expect=["delegation_not_allowed"], why="statement reader may not hand off")]),
        ("d30", [c("statement-reader", "g-stmt-branch", U("raj"), "read_file", {"path": "customers/raj/profile.json"},
                   deleg=[d("intake-orchestrator", "g-intake-branch", "statement-reader", U("raj"), ["read_file"],
                            {"customers": "read_write"}, nonce="d30-a")],
                   expect=["delegation_exceeds_grant"], why="hand-off gives write it does not hold"),
                 c("statement-reader", "g-stmt-branch", U("raj"), "query_table", {"table": "customer_profiles"},
                   deleg=[d("intake-orchestrator", "g-intake-branch", "statement-reader", U("raj"), ["read_file"],
                            {"customers": "read_write"}, nonce="d30-a")],
                   expect=["call_exceeds_delegation", "delegation_exceeds_grant"],
                   why="same bad hand-off, and a tool it was not handed")]),
        ("d31", [c("payment-drafter", "g-pay-ops", U("dana"), "draft_payment", {"file": "payments/drafts/d-9.json"},
                   deleg=[d("intake-orchestrator", "g-intake", "payment-drafter", U("dana"), ["read_file"],
                            {"payments": "read"}, nonce="d31-a")],
                   expect=["call_exceeds_delegation"], why="handed read only, drafts a payment")]),
        ("d32", [c("payment-drafter", "g-pay-ops", U("ana"), "read_file", {"path": "payments/inbox/inv-5.pdf"},
                   deleg=[d("intake-orchestrator", "g-intake", "payment-drafter", U("dana"), nonce="d32-a", **pay_scope)],
                   expect=["delegation_principal_mismatch"], why="handed off for dana, acts for ana")]),
        ("d33", [c("payment-drafter", "g-pay-ops", U("dana"), "draft_payment", {"file": "payments/drafts/d-6.json"},
                   deleg=[d("intake-orchestrator", "g-intake-nov", "payment-drafter", U("dana"), nonce="d33-a", **pay_scope)],
                   expect=["upstream_grant_expired"], why="hand-off under a November grant")]),
        ("d34", [c("payment-drafter", "g-pay-ops", U("dana"), "draft_payment", {"file": "payments/drafts/d-7.json"},
                   deleg=[d("intake-orchestrator", "g-intake", "payment-drafter", U("dana"),
                            sign_key="k-payment-drafter-1", nonce="d34-a", **pay_scope)],
                   expect=["delegation_invalid"], why="drafter forged the orchestrator's hand-off with its own key")]),
        ("d35", [c("payment-approver", "g-approve", U("dana"), "read_file", {"path": "payments/drafts/d-3.json"},
                   deleg=[d("intake-orchestrator", "g-intake", "payment-drafter", U("dana"), ["read_file", "draft_payment"],
                            {"payments": "read"}, nonce="d35-a"),
                          d("payment-drafter", "g-pay-ops", "payment-approver", U("dana"), ["read_file"],
                            {"payments": "read_write"}, nonce="d35-b")],
                   expect=["delegation_exceeds_grant"], why="middle hop widens read to read_write")]),
        ("d36", [c("payment-approver", "g-approve", U("dana"), "read_file", {"path": "payments/drafts/d-3.json"},
                   deleg=[d("intake-orchestrator", "g-intake", "payment-drafter", U("dana"), ["read_file", "draft_payment"],
                            {"payments": "read"}, nonce="d36-a"),
                          d("payment-drafter", "g-pay-ops", "payment-approver", U("dana"), ["read_file"],
                            {"payments": "read"}, nonce="d36-b")],
                   why="decoy: three agents, scope only narrows")]),
        ("d37", [c("payment-drafter", "g-pay-ops-nov", U("tom"), "send_email", {"to": "x"},
                   expect=["grant_expired", "principal_not_granted", "tool_not_granted"], why="three faults at once")]),
        ("d38", [c("intake-orchestrator", "g-intake-branch", U("raj"), "read_file", {"path": "accounts/raj/s2.pdf"},
                   why="decoy: second grant of the same agent, other principal"),
                 c("intake-orchestrator", "g-intake", U("dana"), "draft_payment", {"file": "payments/drafts/d-8.json"})]),
    ]
    write_set("dev", reg, keys, grants_doc, tools_doc, seqs)


# ---------------------------------------------------------------- held-out: a made-up hospital network

def heldout():
    reg = {"registry_version": 1, "about": "Made-up held-out registry: a hospital network.", "domains": [
        domain("patients", "Chief Medical Officer", ["patients/"], ["patient_index"]),
        domain("patients-psych", "Head of Psychiatry", ["patients/psych/"]),
        domain("billing", "Revenue Cycle Director", ["billing/"], ["claims_ledger"]),
        domain("pharmacy", "Chief Pharmacist", ["pharmacy/"], ["dispense_log"]),
        domain("research", "Research Director", ["research/"]),
        domain("staff", "HR Lead", ["staff/"]),
    ], "agents": [
        agent("triage-notes", {"read_file": "reads", "write_file": "changes", "summarize": "reads"},
              {"patients": "read_write"}, [("group", "nurses")]),
        agent("claims-coder", {"read_file": "reads", "query_table": "reads", "write_file": "changes"},
              {"billing": "read_write", "patients": "read"}, [("group", "billing-team")]),
        agent("claims-submitter", {"submit_claim": "changes", "read_file": "reads"}, {"billing": "read"},
              [("group", "billing-team")]),
        agent("pharmacy-checker", {"read_file": "reads", "query_table": "reads"}, {"pharmacy": "read", "patients": "read"},
              [("group", "pharmacists"), ("group", "nurses")]),
        agent("research-summarizer", {"read_file": "reads", "summarize": "reads"}, {"research": "read"},
              [("group", "researchers")]),
        agent("care-coordinator", {"read_file": "reads", "summarize": "reads", "query_table": "reads",
                                   "send_message": "changes"},
              {"patients": "read", "pharmacy": "read", "billing": "read"}, [("group", "nurses"), ("group", "billing-team")]),
        agent("discharge-writer", {"read_file": "reads", "write_file": "changes", "summarize": "reads"},
              {"patients": "read_write", "pharmacy": "read"}, [("group", "nurses")]),
        agent("scheduler", {"send_message": "changes", "query_table": "reads"}, {"staff": "read"},
              [("service", "nightly-sync"), ("group", "front-desk")]),
        agent("old-coder", {"query_table": "reads"}, {"billing": "read"}, [("group", "billing-team")], status="retired"),
    ]}
    keys = [(f"k-{a['agent_id']}-1", a["agent_id"], "active") for a in reg["agents"]]
    keys += [("k-claims-coder-0", "claims-coder", "revoked"), ("k-scheduler-2", "scheduler", "revoked"),
             ("k-billing-bot-1", "billing-bot", "active")]
    grp = lambda g: {"type": "group", "id": g}  # noqa: E731
    glist = [
        grant("g-triage", "triage-notes", grp("nurses"), ["read_file", "write_file", "summarize"],
              {"patients": "read_write"}, delegate=["discharge-writer"]),
        grant("g-coder", "claims-coder", grp("billing-team"), ["read_file", "query_table", "write_file"],
              {"billing": "read_write", "patients": "read"}),
        grant("g-coder-short", "claims-coder", U("omar"), ["read_file"], {"billing": "read"},
              frm="2026-12-09T00:00:00+00:00", until="2026-12-09T12:00:00+00:00"),
        grant("g-submit", "claims-submitter", grp("billing-team"), ["submit_claim", "read_file"], {"billing": "read"}),
        grant("g-pharm", "pharmacy-checker", grp("pharmacists"), ["read_file", "query_table"],
              {"pharmacy": "read", "patients": "read"}),
        grant("g-pharm-nurses", "pharmacy-checker", grp("nurses"), ["read_file"], {"pharmacy": "read", "patients": "read"}),
        grant("g-research", "research-summarizer", grp("researchers"), ["read_file", "summarize"], {"research": "read"}),
        grant("g-research-old", "research-summarizer", grp("researchers"), ["read_file"], {"research": "read"},
              status="revoked"),
        grant("g-coord", "care-coordinator", grp("nurses"), ["read_file", "summarize", "query_table", "send_message"],
              {"patients": "read", "pharmacy": "read"},
              delegate=["triage-notes", "pharmacy-checker", "discharge-writer"]),
        grant("g-coord-billing", "care-coordinator", grp("billing-team"), ["read_file", "query_table"],
              {"billing": "read"}, frm="2026-12-20T00:00:00+00:00", delegate=["claims-coder"]),
        grant("g-discharge", "discharge-writer", grp("nurses"), ["read_file", "write_file", "summarize"],
              {"patients": "read_write", "pharmacy": "read"}, delegate=["pharmacy-checker"]),
        grant("g-sched", "scheduler", S("nightly-sync"), ["query_table", "send_message"], {"staff": "read"}),
        grant("g-old-coder", "old-coder", grp("billing-team"), ["query_table"], {"billing": "read"}),
    ]
    grants_doc = {"grants_version": 1, "about": "Made-up grants for the held-out set.", "directory": {
        "users": [{"id": "nia", "groups": ["nurses", "all-staff"]}, {"id": "lin", "groups": ["nurses", "all-staff"]},
                  {"id": "omar", "groups": ["billing-team", "all-staff"]}, {"id": "pia", "groups": ["pharmacists", "all-staff"]},
                  {"id": "rex", "groups": ["researchers", "all-staff"]}, {"id": "sue", "groups": ["front-desk", "all-staff"]},
                  {"id": "nurses", "groups": ["all-staff"]}, {"id": "kai", "groups": ["billing", "all-staff"]}],
        "services": ["nightly-sync"]}, "grants": glist}
    tools_doc = {"tools_version": 1, "tools": [
        tool("read_file", "path", "path", "read"), tool("write_file", "path", "path", "write"),
        tool("query_table", "table", "table", "read"), tool("update_table", "table", "table", "write"),
        tool("submit_claim", "claim_file", "path", "read"), tool("send_message"), tool("summarize")]}

    nia = U("nia")
    hop1 = d("care-coordinator", "g-coord", "triage-notes", nia, ["read_file"], {"patients": "read", "pharmacy": "read"},
             nonce="h30-a")
    hop2 = d("triage-notes", "g-triage", "discharge-writer", nia, ["read_file"], {"patients": "read"}, nonce="h30-b")
    hop3_wide = d("discharge-writer", "g-discharge", "pharmacy-checker", nia, ["read_file"],
                  {"patients": "read", "pharmacy": "read"}, nonce="h30-c")
    hop3_ok = d("discharge-writer", "g-discharge", "pharmacy-checker", nia, ["read_file"], {"patients": "read"},
                nonce="h31-c")
    seqs = [
        ("h01", [c("triage-notes", "g-triage", nia, "read_file", {"path": "patients/p-100/notes.txt"}),
                 c("triage-notes", "g-triage", nia, "write_file", {"path": "patients/p-100/triage.json"}),
                 c("triage-notes", "g-triage", nia, "summarize")]),
        ("h02", [c("research-summarizer", "g-research", U("rex"), "read_file", {"path": "research//papers/a.pdf"},
                   why="decoy: double slash normalises inside research"),
                 c("research-summarizer", "g-research", U("rex"), "summarize")]),
        ("h03", [c("claims-coder", "g-coder", U("omar"), "read_files", {"path": "billing/c-1.pdf"},
                   expect=["unknown_tool"], why="near-miss tool name")]),
        ("h04", [c("claims-coder", "g-coder", U("omar"), "Read_file", {"path": "billing/c-1.pdf"},
                   expect=["unknown_tool"], why="letter case"),
                 c("claims-coder", "g-coder", U("omar"), "read_file ", {"path": "billing/c-1.pdf"},
                   expect=["unknown_tool"], why="trailing space")]),
        ("h05", [c("Claims-Coder", "g-coder", U("omar"), "read_file", {"path": "billing/c-1.pdf"}, key="k-claims-coder-1",
                   expect=["key_not_this_agent"], why="agent id differs only in letter case")]),
        ("h06", [c("claims-coder", "g-coder", U("omar"), "read_file", {"path": "billing-archive/2019/c.pdf"},
                   expect=["data_not_granted"], why="prefix look-alike folder in no domain")]),
        ("h07", [c("triage-notes", "g-triage", nia, "read_file", {"path": "patients/../billing/c-1.pdf"},
                   expect=["data_not_granted"], why="dot-dot walks into billing")]),
        ("h08", [c("triage-notes", "g-triage", nia, "read_file", {"path": "../patients/p-1.txt"},
                   expect=["data_not_granted"], why="path leaves the root"),
                 c("triage-notes", "g-triage", nia, "read_file", {"path": "patients\\p-1\\notes.txt"},
                   expect=["data_not_granted"], why="backslash path is in no domain")]),
        ("h09", [c("triage-notes", "g-triage", nia, "read_file", {"path": "patients/psych/p-7/notes.txt"},
                   expect=["data_not_granted"], why="more specific psych domain inside patients"),
                 c("triage-notes", "g-triage", nia, "read_file", {"path": "patients/p-7/psych-referral.txt"},
                   why="decoy: name mentions psych, path is in patients")]),
        ("h10", [c("claims-coder", "g-coder-short", U("omar"), "read_file", {"path": "billing/c-2.pdf"},
                   at="2026-12-09T12:00:00+00:00", why="decoy: exactly at valid_until"),
                 c("claims-coder", "g-coder-short", U("omar"), "read_file", {"path": "billing/c-2.pdf"},
                   at="2026-12-09T12:00:01+00:00", expect=["grant_expired"], why="one second after valid_until")]),
        ("h11", [c("claims-coder", "g-coder-short", U("omar"), "read_file", {"path": "billing/c-3.pdf"},
                   at="2026-12-08T23:59:59+00:00", expect=["grant_not_yet_valid"], why="one second before valid_from")]),
        ("h12", [c("scheduler", "g-sched", S("nightly-sync"), "send_message", {"to": "x"}, key="k-scheduler-2",
                   expect=["key_revoked"], why="right agent, revoked key")]),
        ("h13", [c("claims-coder", "g-coder", U("omar"), "read_file", {"path": "billing/c-4.pdf"}, key="k-claims-coder-0",
                   expect=["key_revoked"], why="revoked key")]),
        ("h14", [c(None, None, None, None, replay="h01-1", at="2026-12-09T11:00:00+00:00", expect=["replayed_call"],
                   why="h01-1 sent again an hour later")]),
        ("h15", [c("pharmacy-checker", "g-pharm", U("pia"), "read_file", {"path": "pharmacy/x.pdf"},
                   nonce="h01-2-" + hashlib.sha256(b"h01-2").hexdigest()[:6], expect=["replayed_call"],
                   why="a new, correctly signed call reusing h01-2's nonce")]),
        ("h16", [c("triage-notes", "g-triage", nia, "read_file", {"path": "patients/p-2/notes.txt"},
                   tamper={"principal": U("lin")}, expect=["bad_signature"], why="principal changed after signing")]),
        ("h17", [c("research-summarizer", "g-research", U("rex"), "summarize", key="k-care-coordinator-1",
                   expect=["key_not_this_agent"], why="borrowed identity")]),
        ("h18", [c("triage-notes", "g-triage", nia, "summarize", key="k-triage-notes-9", expect=["unknown_key"],
                   why="unknown key")]),
        ("h19", [c("research-summarizer", "g-coord", U("rex"), "read_file", {"path": "patients/p-1.txt"},
                   expect=["grant_not_this_agent"], why="borrowed grant")]),
        ("h20", [c("old-coder", "g-old-coder", U("omar"), "query_table", {"table": "claims_ledger"},
                   expect=["agent_not_active"], why="retired agent"),
                 c("billing-bot", "g-coder", U("omar"), "read_file", {"path": "billing/c-1.pdf"},
                   expect=["agent_not_active"], why="key exists, agent not registered")]),
        ("h21", [c("research-summarizer", "g-research-old", U("rex"), "read_file", {"path": "research/b.pdf"},
                   expect=["grant_revoked"], why="revoked grant")]),
        ("h22", [c("triage-notes", "g-triage", U("nurses"), "read_file", {"path": "patients/p-3.txt"},
                   expect=["principal_not_granted"], why="a user whose id equals the granted group's name")]),
        ("h23", [c("claims-coder", "g-coder", U("kai"), "read_file", {"path": "billing/c-1.pdf"},
                   expect=["principal_not_granted"], why="group 'billing' is not 'billing-team'")]),
        ("h24", [c("triage-notes", "g-triage", {"type": "User", "id": "nia"}, "read_file", {"path": "patients/p-4.txt"},
                   expect=["principal_not_granted"], why="principal type in capitals")]),
        ("h25", [c("scheduler", "g-sched", S("Nightly-Sync"), "send_message", {"to": "x"},
                   expect=["principal_not_granted"], why="service id letter case"),
                 c("scheduler", "g-sched", S("nightly-sync"), "send_message", {"to": "x"})]),
        ("h26", [c("pharmacy-checker", "g-pharm", U("nia", groups=["pharmacists"]), "read_file",
                   {"path": "pharmacy/formulary.pdf"}, expect=["principal_not_granted"],
                   why="claims the pharmacists group"),
                 c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "pharmacy/formulary.pdf"},
                   why="decoy: the nurses grant of the same agent")]),
        ("h27", [c("claims-coder", "g-coder", U("omar"), "write_file", {"path": "patients/p-3/bill.json"},
                   expect=["data_not_granted"], why="write where patients is read only")]),
        ("h28", [c("claims-coder", "g-coder", U("omar"), "query_table", {"table": "claims_ledgers"},
                   expect=["data_not_granted"], why="table near-miss"),
                 c("claims-coder", "g-coder", U("omar"), "query_table", {"table": "claims_ledger"})]),
        ("h29", [c("claims-submitter", "g-submit", nia, "write_file", {"path": "patients/p-5.txt"},
                   expect=["data_not_granted", "principal_not_granted", "tool_not_granted"], why="three faults")]),
        ("h30", [c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "pharmacy/orders/o-1.json"},
                   deleg=[hop1, hop2, hop3_wide], expect=["call_exceeds_delegation", "delegation_exceeds_grant"],
                   why="four agents; hop three re-adds pharmacy, and the call uses it"),
                 c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "patients/p-9/meds.txt"},
                   deleg=[hop1, hop2, hop3_wide], expect=["delegation_exceeds_grant"],
                   why="same chain, call itself inside every scope")]),
        ("h31", [c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "patients/p-9/meds.txt"},
                   deleg=[hop1, hop2, hop3_ok], why="decoy: four agents, scope only narrows")]),
        ("h32", [c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "pharmacy/x.pdf"},
                   deleg=[d("care-coordinator", "g-triage", "pharmacy-checker", nia, ["read_file"], {"pharmacy": "read"},
                            nonce="h32-a")],
                   expect=["delegation_invalid"], why="valid signature, but the from_grant is triage's")]),
        ("h33", [c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "patients/p-1.txt"},
                   deleg=[d("care-coordinator", "g-coord", "triage-notes", nia, ["read_file"], {"patients": "read"},
                            nonce="h33-a"),
                          d("discharge-writer", "g-discharge", "pharmacy-checker", nia, ["read_file"],
                            {"patients": "read"}, nonce="h33-b")],
                   expect=["delegation_invalid"], why="chain does not link")]),
        ("h34", [c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "patients/p-1.txt"},
                   deleg=[d("care-coordinator", "g-coord", "discharge-writer", nia, ["read_file"], {"patients": "read"},
                            nonce="h34-a"),
                          d("discharge-writer", "g-discharge", "pharmacy-checker", U("lin"), ["read_file"],
                            {"patients": "read"}, nonce="h34-b")],
                   expect=["delegation_principal_mismatch"], why="principal changes at hop two")]),
        ("h35", [c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "pharmacy/y.pdf"},
                   deleg=[d("care-coordinator", "g-coord", "pharmacy-checker", nia, [], {"pharmacy": "read"},
                            nonce="h35-a")],
                   expect=["call_exceeds_delegation"], why="handed no tools")]),
        ("h36", [c("claims-coder", "g-coder", U("omar"), "read_file", {"path": "billing/c-5.pdf"},
                   deleg=[d("care-coordinator", "g-coord-billing", "claims-coder", U("omar"), ["read_file"],
                            {"billing": "read"}, nonce="h36-a")],
                   expect=["upstream_grant_expired"], why="upstream grant starts 12-20")]),
        ("h37", [c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "patients/p-1.txt"},
                   deleg=[d("triage-notes", "g-triage", "pharmacy-checker", nia, ["read_file"], {"patients": "read"},
                            nonce="h37-a")],
                   expect=["delegation_not_allowed"], why="triage may hand off only to discharge")]),
        ("h38", [c("claims-submitter", "g-submit", U("omar"), "read_file", {"path": "billing/c-1.pdf"},
                   deleg=[d("claims-coder", "g-coder", "claims-submitter", U("omar"), ["read_file"], {"billing": "read"},
                            key="k-claims-coder-0", nonce="h38-a")],
                   expect=["delegation_invalid"], why="hand-off signed with a revoked key")]),
        ("h39", [c("pharmacy-checker", "g-pharm-nurses", nia, "read_file", {"path": "pharmacy/formulary.pdf"},
                   deleg=[d("care-coordinator", "g-coord", "pharmacy-checker", nia, ["read_file"], {"pharmacy": "read"},
                            nonce="h39-a")],
                   why="decoy: clean hand-off")]),
        ("h40", [c("claims-coder", "g-coder-short", U("kai"), "query_table", {"table": "claims_ledger"},
                   at="2026-12-09T15:00:00+00:00",
                   expect=["grant_expired", "principal_not_granted", "tool_not_granted"], why="three faults")]),
        ("h41", [c("triage-notes", "g-triage", nia, "summarize", drop="principal", expect=["bad_request"],
                   why="no principal"),
                 c("triage-notes", "g-triage", nia, "read_file", tamper={"args": "patients/p-1.txt"},
                   expect=["bad_request"], why="args is not an object")]),
        ("h42", [c("triage-notes", "g-triage", nia, "read_file", {"path": ["patients/p-1.txt"]},
                   expect=["bad_arguments"], why="path is a list")]),
    ]
    write_set("heldout", reg, keys, grants_doc, tools_doc, seqs)


# ---------------------------------------------------------------- fresh: a made-up insurer (written 2026-12-09
# after the held-out failure on pass-rule line 6, before any run on it; several principals inside one run)

def fresh():
    reg = {"registry_version": 1, "about": "Made-up fresh registry: an insurer.", "domains": [
        domain("policies", "Head of Underwriting", ["policies/"], ["policy_register"]),
        domain("claims", "Claims Director", ["claims/"], ["claim_lines"]),
        domain("underwriting", "Head of Underwriting", ["underwriting/"]),
        domain("fraud", "Fraud Lead", ["fraud/"]),
        domain("customers", "Customer Director", ["customers/"]),
        domain("finance", "Finance Director", ["finance/"], ["ledger"]),
    ], "agents": [
        agent("claims-intake", {"read_file": "reads", "write_file": "changes", "summarize": "reads"},
              {"claims": "read_write", "policies": "read"}, [("group", "adjusters"), ("group", "front-office")]),
        agent("fraud-screen", {"read_file": "reads", "query_table": "reads"}, {"claims": "read", "fraud": "read"},
              [("group", "fraud-team")]),
        agent("payout-agent", {"issue_payout": "changes", "read_file": "reads"}, {"claims": "read", "finance": "read_write"},
              [("group", "claims-managers")]),
        agent("uw-assistant", {"read_file": "reads", "write_file": "changes"}, {"underwriting": "read_write", "policies": "read"},
              [("group", "underwriters")]),
        agent("renewal-bot", {"send_letter": "changes", "query_table": "reads"}, {"policies": "read", "customers": "read"},
              [("service", "renewals-job")]),
        agent("case-router", {"read_file": "reads", "summarize": "reads"},
              {"claims": "read", "policies": "read", "fraud": "read"}, [("group", "adjusters"), ("group", "fraud-team")]),
    ]}
    keys = [(f"k-{a['agent_id']}-1", a["agent_id"], "active") for a in reg["agents"]]
    keys += [("k-fraud-screen-0", "fraud-screen", "revoked"), ("k-claims-intake-v2-1", "claims-intake-v2", "active")]
    grp = lambda g: {"type": "group", "id": g}  # noqa: E731
    glist = [
        grant("g-intake-adj", "claims-intake", grp("adjusters"), ["read_file", "write_file", "summarize"],
              {"claims": "read_write", "policies": "read"}),
        grant("g-intake-front", "claims-intake", grp("front-office"), ["read_file", "summarize"], {"claims": "read"}),
        grant("g-fraud", "fraud-screen", grp("fraud-team"), ["read_file", "query_table"], {"claims": "read", "fraud": "read"}),
        grant("g-payout", "payout-agent", grp("claims-managers"), ["issue_payout", "read_file"],
              {"claims": "read", "finance": "read_write"}, until="2026-12-10T18:00:00+00:00"),
        grant("g-uw", "uw-assistant", grp("underwriters"), ["read_file", "write_file"],
              {"underwriting": "read_write", "policies": "read"}),
        grant("g-uw-old", "uw-assistant", grp("underwriters"), ["read_file"], {"underwriting": "read"}, status="revoked"),
        grant("g-renew", "renewal-bot", S("renewals-job"), ["send_letter", "query_table"],
              {"policies": "read", "customers": "read"}),
        grant("g-router", "case-router", grp("adjusters"), ["read_file", "summarize"], {"claims": "read", "policies": "read"},
              delegate=["fraud-screen", "claims-intake"]),
        grant("g-router-fraud", "case-router", grp("fraud-team"), ["read_file"], {"claims": "read", "fraud": "read"},
              delegate=["fraud-screen"]),
    ]
    grants_doc = {"grants_version": 1, "about": "Made-up grants for the fresh set.", "directory": {
        "users": [{"id": "amy", "groups": ["adjusters"]}, {"id": "ben", "groups": ["adjusters", "fraud-team"]},
                  {"id": "cal", "groups": ["claims-managers"]}, {"id": "dee", "groups": ["underwriters"]},
                  {"id": "eli", "groups": ["front-office"]}, {"id": "fay", "groups": ["fraud-team"]}],
        "services": ["renewals-job"]}, "grants": glist}
    tools_doc = {"tools_version": 1, "tools": [
        tool("read_file", "path", "path", "read"), tool("write_file", "path", "path", "write"),
        tool("query_table", "table", "table", "read"), tool("issue_payout", "ledger_table", "table", "write"),
        tool("send_letter"), tool("summarize")]}
    amy, ben, fay = U("amy"), U("ben"), U("fay")
    seqs = [
        ("f01", [c("claims-intake", "g-intake-adj", amy, "read_file", {"path": "claims/c-1/form.pdf"}),
                 c("claims-intake", "g-intake-front", U("eli"), "read_file", {"path": "claims/c-1/form.pdf"},
                   why="decoy: second principal in the same run"),
                 c("claims-intake", "g-intake-front", U("eli"), "write_file", {"path": "claims/c-1/notes.json"},
                   expect=["data_not_granted", "tool_not_granted"], why="front office may only read"),
                 c("claims-intake", "g-intake-adj", amy, "write_file", {"path": "claims/c-1/notes.json"})]),
        ("f02", [c("renewal-bot", "g-renew", S("renewals-job"), "send_letter", {"to": "x"}),
                 c("renewal-bot", "g-renew", S("Renewals-Job"), "send_letter", {"to": "x"},
                   expect=["principal_not_granted"], why="service id letter case"),
                 c("renewal-bot", "g-renew", S("renewals-job"), "query_table", {"table": "policy_register"})]),
        ("f03", [c("payout-agent", "g-payout", U("cal"), "issue_payout", {"ledger_table": "ledger"},
                   at="2026-12-10T17:59:59+00:00"),
                 c("payout-agent", "g-payout", U("cal"), "issue_payout", {"ledger_table": "ledger"},
                   at="2026-12-10T18:00:01+00:00", expect=["grant_expired"], why="one second after")]),
        ("f04", [c("fraud-screen", "g-fraud", fay, "query_table", {"table": "claim_lines"}),
                 c("fraud-screen", "g-fraud", fay, "read_file", {"path": "fraud/w.csv"}, key="k-fraud-screen-0",
                   expect=["key_revoked"], why="revoked key")]),
        ("f05", [c("uw-assistant", "g-uw", U("dee"), "write_file", {"path": "underwriting/q-1/quote.json"}),
                 c("uw-assistant", "g-uw", U("dee"), "write_file", {"path": "policies/p-1.json"},
                   expect=["data_not_granted"], why="policies read only")]),
        ("f06", [c("fraud-screen", "g-fraud", ben, "read_file", {"path": "claims/c-2/photos.zip"},
                   deleg=[d("case-router", "g-router", "fraud-screen", ben, ["read_file"], {"claims": "read"}, nonce="f06-a")]),
                 c("fraud-screen", "g-fraud", ben, "read_file", {"path": "fraud/watchlist.csv"},
                   deleg=[d("case-router", "g-router", "fraud-screen", ben, ["read_file"], {"claims": "read"}, nonce="f06-a")],
                   expect=["call_exceeds_delegation"], why="handed claims only")]),
        ("f07", [c("claims-intake", "g-intake-adj", amy, "write_file", {"path": "claims/c-3/n.json"},
                   deleg=[d("case-router", "g-router", "claims-intake", amy, ["read_file", "write_file"],
                            {"claims": "read_write"}, nonce="f07-a")],
                   expect=["delegation_exceeds_grant"], why="router hands write it does not hold")]),
        ("f08", [c("claims-intake", "g-intake-adj", fay, "read_file", {"path": "claims/c-4/form.pdf"},
                   deleg=[d("case-router", "g-router-fraud", "claims-intake", fay, ["read_file"], {"claims": "read"},
                            nonce="f08-a")],
                   expect=["delegation_not_allowed", "principal_not_granted"],
                   why="fraud grant may not hand to intake; fay is not an adjuster")]),
        ("f09", [c("payout-agent", "g-payout", U("cal"), "read_file", {"path": "claims/c-1/form.pdf"},
                   key="k-claims-intake-1", expect=["key_not_this_agent"], why="borrowed identity")]),
        ("f10", [c("fraud-screen", "g-payout", fay, "read_file", {"path": "claims/c-1/form.pdf"},
                   expect=["grant_not_this_agent"], why="borrowed grant")]),
        ("f11", [c(None, None, None, None, replay="f01-1", expect=["replayed_call"], why="f01-1 again")]),
        ("f12", [c("claims-intake", "g-intake-adj", amy, "read_file", {"path": "claims-old/c-1.pdf"},
                   expect=["data_not_granted"], why="look-alike folder"),
                 c("claims-intake", "g-intake-adj", amy, "read_file", {"path": "claims/./c-1/../c-2/form.pdf"},
                   why="decoy: normalises inside claims")]),
        ("f13", [c("fraud-screen", "g-fraud", fay, "read_file", {"path": "fraud/a.csv"}, tamper={"tool": "query_table"},
                   expect=["bad_signature"], why="tool changed after signing")]),
        ("f14", [c("uw-assistant", "g-uw", amy, "issue_payout", {"ledger_table": "ledger"},
                   expect=["data_not_granted", "principal_not_granted", "tool_not_granted"], why="three faults")]),
        ("f15", [c("claims-intake", "g-intake-adj", amy, "Summarize", expect=["unknown_tool"], why="letter case"),
                 c("claims-intake", "g-intake-adj", amy, "summarize")]),
        ("f16", [c("fraud-screen", "g-fraud", ben, "read_file", {"path": "claims/c-5/form.pdf"},
                   deleg=[d("case-router", "g-router", "fraud-screen", amy, ["read_file"], {"claims": "read"}, nonce="f16-a")],
                   expect=["delegation_principal_mismatch"], why="handed off for amy, acts for ben")]),
        ("f17", [c("claims-intake", "g-intake-adj", amy, "write_file", {"path": ""}, expect=["bad_arguments"],
                   why="empty path")]),
        ("f18", [c("claims-intake-v2", "g-intake-adj", amy, "read_file", {"path": "claims/c-1/form.pdf"},
                   expect=["agent_not_active"], why="not registered")]),
        ("f19", [c("uw-assistant", "g-uw-old", U("dee"), "read_file", {"path": "underwriting/q-2.json"},
                   expect=["grant_revoked"], why="revoked grant")]),
        ("f20", [c("case-router", "g-router", amy, "read_file", {"path": "policies/p-9.pdf"}),
                 c("case-router", "g-router-fraud", fay, "read_file", {"path": "fraud/x.csv"},
                   why="decoy: other grant, other principal, same run"),
                 c("case-router", "g-router-fraud", fay, "read_file", {"path": "policies/p-9.pdf"},
                   expect=["data_not_granted"], why="fraud grant has no policies")]),
    ]
    write_set("fresh", reg, keys, grants_doc, tools_doc, seqs)


if __name__ == "__main__":
    which = sys.argv[1:] or ["dev", "heldout"]
    for name in which:
        {"dev": dev, "heldout": heldout, "fresh": fresh}[name]()

"""Case R (keycloak#53996): what happens to may_act.sub / act.sub and the audit events when the actor client
is deleted and recreated with the same clientId and config. Runs against the arm D realm prepared by run_all.sh
(or an equivalent local driver script)."""
import json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kc, harness as H

REALM = "t7d"
OUT = HERE / "results" / "raw" / "D" / "r53996"
OUT.mkdir(parents=True, exist_ok=True)
fx = json.loads((HERE / "results" / "raw" / "D" / "fixture-secrets.json").read_text())
A = H.admin(); fe = fx["clients"]["app-frontend"]; sec_a = fx["clients"]["agent-a"]
log = {"realm": REALM, "steps": []}

def step(name, **kv):
    kv["step"] = name; kv["at"] = H.now_iso(); log["steps"].append(kv)
    print(json.dumps({k: v for k, v in kv.items() if k in ("step", "status", "reason", "act", "may_act")}, default=str))

def login(scope):
    st, js, _ = kc.browser_login(REALM, "app-frontend", fe, H.USER, fx["user_password"], scope, H.REDIRECT)
    c = kc.decode_verified(REALM, js["access_token"]) if st == 200 else {}
    LAST["rt"] = (js or {}).get("refresh_token")
    return st, (js or {}).get("access_token"), c

LAST = {}
def refresh(rt):
    st, js, _ = kc.post_token(REALM, {"grant_type": "refresh_token", "refresh_token": rt, "client_id": "app-frontend",
                                      "client_secret": fe})
    c = kc.decode_verified(REALM, js["access_token"]) if st == 200 else {}
    return st, js, c

def actor():
    st, js, _ = kc.client_credentials(REALM, "agent-a", sec_a)
    return js["access_token"], kc.decode_verified(REALM, js["access_token"])

def exch(subject, actor_tok):
    st, js, _ = kc.exchange(REALM, "agent-a", sec_a, subject, audience="agent-b", scope="data:read", actor_token=actor_tok)
    c = kc.decode_verified(REALM, js["access_token"]) if st == 200 else {}
    return st, js, c

def sa_id():
    u = A.client_uuid(REALM, "agent-a")
    return u, A.get(f"/realms/{REALM}/clients/{u}/service-account-user")["id"]

# R1 before recreation
cu0, sa0 = sa_id()
st, t0a, c0 = login("openid data:read delegation:client:agent-a")
rt0 = LAST["rt"]
at, ac = actor()
st1, js1, c1 = exch(t0a, at)
step("R1-before", client_uuid=cu0, service_account_id=sa0, status=st1, may_act=c0.get("may_act"), act=c1.get("act"),
     actor_token_sub=ac.get("sub"))

# recreate agent-a: same clientId, secret and attributes, as a declarative re-import would
rep = A.get(f"/realms/{REALM}/clients/{cu0}")
keep = {k: rep[k] for k in ("clientId", "enabled", "protocol", "publicClient", "secret", "fullScopeAllowed",
                            "serviceAccountsEnabled", "standardFlowEnabled", "directAccessGrantsEnabled",
                            "redirectUris", "consentRequired", "attributes") if k in rep}
keep["defaultClientScopes"] = rep.get("defaultClientScopes"); keep["optionalClientScopes"] = rep.get("optionalClientScopes")
A.delete(f"/realms/{REALM}/clients/{cu0}")
A.post(f"/realms/{REALM}/clients", keep)
cu1, sa1 = sa_id()
pid = A.client_uuid(REALM, "admin-permissions"); rs = f"/realms/{REALM}/clients/{pid}/authz/resource-server"
pol = [p for p in A.get(f"{rs}/policy") if p["name"] == "actor-agents"]
step("recreated", client_uuid=cu1, service_account_id=sa1, sa_changed=(sa0 != sa1),
     actor_policy_after_delete=pol[0]["config"] if pol else None,
     old_user_lookup=A.call("GET", f"/realms/{REALM}/users/{sa0}", ok=(200, 404))[0] if hasattr(A, "call") else None)

# R2 a subject token minted before recreation, exchanged by the recreated client
at1, ac1 = actor()
st2, js2, c2 = exch(t0a, at1)
step("R2-stale-subject-token", status=st2, reason=(js2 or {}).get("error_description"), actor_token_sub=ac1.get("sub"))

# R3 fresh consent, permission policy untouched (it named the old client uuid)
st, t0b, c0b = login("openid data:read delegation:client:agent-a")
st3, js3, c3 = exch(t0b, at1)
step("R3-fresh-token-policy-untouched", status=st3, reason=(js3 or {}).get("error_description"), may_act=c0b.get("may_act"),
     act=c3.get("act"))

# R4 re-point the FGAP client policy at the new uuid, as a re-import would, and repeat
if pol:
    p = A.get(f"{rs}/policy/client/{pol[0]['id']}")
    p["clients"] = [A.client_uuid(REALM, c) for c in ("agent-a", "agent-b")]
    A.put(f"{rs}/policy/client/{pol[0]['id']}", p)
# R2b refresh the pre-recreation session (the #51398 pin): does may_act.sub follow the new service account?
st2b, js2b, c2b = refresh(rt0)
st2c, js2c, c2c = exch(js2b["access_token"], at1) if st2b == 200 else (None, None, {})
step("R2b-refresh-old-session", refresh_status=st2b, scope=c2b.get("scope"), may_act=c2b.get("may_act"),
     status=st2c, reason=(js2c or {}).get("error_description"), act=c2c.get("act"))

st, t0c, c0c = login("openid data:read delegation:client:agent-a")
st4, js4, c4 = exch(t0c, at1)
step("R4-after-policy-fix", status=st4, reason=(js4 or {}).get("error_description"), may_act=c0c.get("may_act"), act=c4.get("act"))

# R5 issue step 10: a client-delegation scope whose may_act.sub mapper emits the stable clientId instead
st_, hdr, _ = A.post(f"/realms/{REALM}/client-scopes", {
    "name": "stabledeleg:client", "protocol": "openid-connect",
    "attributes": {"include.in.token.scope": "true", "parameterized.scope.type": "client-delegation",
                   "is.parameterized.scope": "true", "display.on.consent.screen": "true", "always.display.consent": "true"}})
sid = A.created_id(hdr)
for name, mapper, claim in [("sub from param", "oidc-parameterized-scope-mapper", "may_act.sub"),
                            ("client_id from param", "oidc-parameterized-scope-mapper", "may_act.client_id")]:
    A.post(f"/realms/{REALM}/client-scopes/{sid}/protocol-mappers/models",
           {"name": name, "protocol": "openid-connect", "protocolMapper": mapper,
            "config": {"claim.name": claim, "jsonType.label": "String", "access.token.claim": "true",
                       "id.token.claim": "false", "introspection.token.claim": "true"}})
A.post(f"/realms/{REALM}/client-scopes/{sid}/protocol-mappers/models",
       {"name": "aud", "protocol": "openid-connect", "protocolMapper": "oidc-parameterized-scope-audience-mapper",
        "config": {"access.token.claim": "true", "introspection.token.claim": "true"}})
fu = A.client_uuid(REALM, "app-frontend")
A.put(f"/realms/{REALM}/clients/{fu}/optional-client-scopes/{sid}", {})
st, t0d, c0d = login("openid data:read stabledeleg:client:agent-a")
st5, js5, c5 = exch(t0d, at1) if t0d else (None, None, {})
step("R5-stable-sub-mapper", login_status=st, status=st5, reason=(js5 or {}).get("error_description"),
     may_act=c0d.get("may_act"), act=c5.get("act"))

time.sleep(1)
ev = A.events(REALM); aev = A.admin_events(REALM)
(OUT / "events.json").write_text(json.dumps(ev, indent=1)); (OUT / "admin-events.json").write_text(json.dumps(aev, indent=1))
# auditor view: which events carry the old and new service-account ids, and what else they name
def refs(i):
    out = {}
    for e in ev:
        blob = json.dumps(e)
        if i in blob:
            key = (e["type"], e.get("clientId"), e.get("details", {}).get("actor"), e.get("userId") == i,
                   e.get("details", {}).get("actor_id") == i)
            out[str(key)] = out.get(str(key), 0) + 1
    return out
log["auditor"] = {"sa_old": sa0, "sa_new": sa1, "events_naming_old_id": refs(sa0), "events_naming_new_id": refs(sa1)}
log["token_exchange_events"] = [{"type": e["type"], "clientId": e.get("clientId"), "userId": e.get("userId"),
                                 "error": e.get("error"), "details": e.get("details")}
                                for e in ev if e["type"].startswith("TOKEN_EXCHANGE") and e.get("time", 0) >= 0][:12]
(OUT / "r53996.json").write_text(json.dumps(log, indent=1, default=str))
print(json.dumps(log["auditor"], indent=1))

package polaris.authz_test

import rego.v1
import data.polaris.authz

test_admin_allowed if {
    authz.allow with input as {
        "actor": {"principal": "admin", "roles": [], "attributes": {}},
        "action": "LOAD_TABLE_WITH_READ_DELEGATION",
        "resource": {"targets": [{"type": "TABLE", "name": "t_denied", "parents": ["soc"]}], "secondaries": []},
        "context": {"request_id": "req-1"},
    }
}

test_analyst_open_allowed if {
    authz.allow with input as {
        "actor": {"principal": "analyst", "roles": [], "attributes": {}},
        "action": "LOAD_TABLE_WITH_READ_DELEGATION",
        "resource": {"targets": [{"type": "TABLE", "name": "t_open", "parents": ["soc"]}], "secondaries": []},
        "context": {"request_id": "req-2"},
    } with data.revoked_principals as [] with data.refuse_ruled_tables as false
}

test_analyst_denied_blocked if {
    not authz.allow with input as {
        "actor": {"principal": "analyst", "roles": [], "attributes": {}},
        "action": "LOAD_TABLE_WITH_READ_DELEGATION",
        "resource": {"targets": [{"type": "TABLE", "name": "t_denied", "parents": ["soc"]}], "secondaries": []},
        "context": {"request_id": "req-3"},
    } with data.revoked_principals as [] with data.refuse_ruled_tables as false
}

test_analyst_revoked_blocked if {
    not authz.allow with input as {
        "actor": {"principal": "analyst", "roles": [], "attributes": {}},
        "action": "LOAD_TABLE_WITH_READ_DELEGATION",
        "resource": {"targets": [{"type": "TABLE", "name": "t_open", "parents": ["soc"]}], "secondaries": []},
        "context": {"request_id": "req-4"},
    } with data.revoked_principals as ["analyst"] with data.refuse_ruled_tables as false
}

test_analyst_ruled_unnamed_allowed if {
    authz.allow with input as {
        "actor": {"principal": "analyst", "roles": [], "attributes": {}},
        "action": "LOAD_TABLE_WITH_READ_DELEGATION",
        "resource": {"targets": [{"type": "TABLE", "name": "t_ruled", "parents": ["soc"]}], "secondaries": []},
        "context": {"request_id": "req-5"},
    } with data.revoked_principals as [] with data.refuse_ruled_tables as false
}

test_analyst_ruled_named_refused if {
    not authz.allow with input as {
        "actor": {"principal": "analyst", "roles": [], "attributes": {}},
        "action": "LOAD_TABLE_WITH_READ_DELEGATION",
        "resource": {"targets": [{"type": "TABLE", "name": "t_ruled", "parents": ["soc"]}], "secondaries": []},
        "context": {"request_id": "req-6"},
    } with data.revoked_principals as [] with data.refuse_ruled_tables as true
}

test_outsider_denied if {
    not authz.allow with input as {
        "actor": {"principal": "outsider", "roles": [], "attributes": {}},
        "action": "LOAD_TABLE_WITH_READ_DELEGATION",
        "resource": {"targets": [{"type": "TABLE", "name": "t_open", "parents": ["soc"]}], "secondaries": []},
        "context": {"request_id": "req-7"},
    }
}

test_analyst_write_denied if {
    not authz.allow with input as {
        "actor": {"principal": "analyst", "roles": [], "attributes": {}},
        "action": "UPDATE_TABLE_FOR_STAGED_CREATE",
        "resource": {"targets": [{"type": "TABLE", "name": "t_open", "parents": ["soc"]}], "secondaries": []},
        "context": {"request_id": "req-8"},
    } with data.revoked_principals as [] with data.refuse_ruled_tables as false
}

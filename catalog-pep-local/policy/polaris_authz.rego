package polaris.authz

import rego.v1

# Default deny — per PREREGISTRATION-2026-12-06.md
default allow := false

# Internal admin principal may perform any catalog/table operation
allow if {
    input.actor.principal == "root"
}

allow if {
    input.actor.principal == "admin"
}

# Dynamic override flag in data.json for C3 revoke-window test
analyst_revoked if {
    data.revoked_principals[_] == input.actor.principal
}

# Named row/column-ruled table refusal mode (controlled via data.json)
ruled_table_refused(name) if {
    data.refuse_ruled_tables == true
    name == "t_ruled"
}

target_names contains t.name if {
    some t in input.resource.targets
}

secondary_names contains s.name if {
    some s in input.resource.secondaries
}

all_resource_names := target_names | secondary_names

# Read-only operations allowed for analyst when NOT revoked
read_actions := {
    "LOAD_TABLE_WITH_READ_DELEGATION",
    "LOAD_TABLE_WITHOUT_READ_DELEGATION",
    "READ_TABLE_PROPERTIES",
    "LIST_TABLES",
    "LIST_NAMESPACES",
    "LOAD_NAMESPACE_METADATA",
    "GET_TABLE_STORAGE_CONFIG",
    "READ_VIEW_PROPERTIES",
    "LOAD_VIEW",
    "LIST_VIEWS",
    "GET_CATALOG_PROPERTIES",
    "GET_CATALOG",
    "CHECK_TABLE_EXISTS",
    "CHECK_NAMESPACE_EXISTS",
}

# Allow analyst read operations on t_open (and t_ruled when not named for refusal)
allow if {
    input.actor.principal == "analyst"
    not analyst_revoked
    input.action in read_actions
    not "t_denied" in all_resource_names
    not some_refused_ruled
}

some_refused_ruled if {
    some name in all_resource_names
    ruled_table_refused(name)
}

# Explicitly deny outsider everywhere (covered by default allow := false)

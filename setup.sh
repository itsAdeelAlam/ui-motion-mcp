#!/usr/bin/env bash
# Compatibility alias for the earlier prototype.
exec bash "$(dirname -- "${BASH_SOURCE[0]}")/install.sh" "$@"

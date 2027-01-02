# Compare each function with the official Unreal toolsets

Status: proposed (nothing is removed until the maintainer approves it)

## Context

Unreal Engine 5.8 ships its own toolsets for the experimental MCP server. A function that repeats an official one costs maintenance and confuses an agent that sees both. On 2027-01-02 the Toolset Registry of Unreal Editor `5.8.4-58902052+++UE5+Release-5.8` on Windows was read with `unreal.ToolsetRegistry.get_all_toolset_json_schemas()`: 61 toolsets and 899 functions, this one included. The comparison reads names, descriptions and parameters. The official functions were not run.

## Decision

Proposal: keep five functions and reduce `fix_assets`.

| Function | Official equivalent in 5.8.4 | Proposal | Reason |
|---|---|---|---|
| `import_static_mesh` | `StaticMeshTools.import_file`, `set_nanite_enabled`, `generate_convex_collisions` | keep | One call names, imports, decides Nanite by triangle count, adds collision, limits textures and records provenance, with `dry_run`. The official path is several calls and has no provenance. |
| `import_batch` | none (`ProgrammaticToolset.execute_tool_script` can batch official calls) | keep | No official function reads a manifest or continues from a cursor. |
| `validate_assets` | none (getters such as `StaticMeshTools.get_triangle_count` and `TextureTools.get_size`) | keep | The official getters return values; none gives a verdict against rules. |
| `fix_assets` | `AssetTools.move`, `StaticMeshTools.set_nanite_enabled`; partly `generate_convex_collisions` and `ObjectTools.set_properties` | reduce | `rename_with_redirector` and `toggle_nanite` repeat an official function. Keep `set_texture_max_size`, `set_lod_group` and `add_simple_collision`: the official collision builds convex hulls, and the generic property setter has no `dry_run`. |
| `write_provenance` | `AssetTools.update_metadata_tags` | keep | The official function writes any tag. This one checks the C1 record and has `dry_run`. |
| `export_provenance_log` | none (`AssetTools.get_metadata_tags` reads one asset) | keep | No official function exports a folder or adds the cost by service. |

Before `rename_with_redirector` is removed, run `AssetTools.move` in the editor and check whether it leaves a redirector; its description does not say.

## Consequences

The toolset stays as it is for now. The comparison must be repeated when the engine version changes, because the official toolsets are experimental.

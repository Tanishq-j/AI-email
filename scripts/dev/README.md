# Developer & Debug Scripts (Spec 05 §6.4)

These scripts are developer utilities and debug helpers from legacy setup phases. They are not part of runtime application code and must never be imported by backend production modules.

- `cleanup.py`: Legacy script for cleaning up test and temporary artifacts.
- `cleanup_n8n_v2.py`: Developer utility for cleaning up orphaned n8n workflows and webhook endpoints.
- `fix_n8n.py`: Developer utility for fixing template nodes and credentials in local n8n instances.
- `generate_n8n_v3.py`: Workflow template generation utility for n8n orchestrations.

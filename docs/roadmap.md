# SmartLit Roadmap

## v4.1 (Planned)

### RAG Citation Relevance Verification
- **Status**: Planned
- **Description**: Post-generation verification that cited sources are semantically relevant to the claims they support. Currently, citation verification only checks that the cited index [1][2] exists in the retrieved set, not whether the content actually supports the claim.
- **Approach**: Embed each cited excerpt and compare cosine similarity with the claim text. Flag low-similarity citations for review.

### Enhanced System Monitoring
- Real CPU/memory/disk usage metrics via psutil API endpoints
- Pipeline throughput metrics (files/minute, tokens/minute)
- Historical performance charts in SystemDiagnostics

### Multi-User Support
- User authentication with role-based access control
- Per-user literature collections
- Shared library with permission management

### Advanced Knowledge Graph
- Interactive graph visualization in the browser (D3.js / Cytoscape.js)
- Entity extraction from full text (not just metadata)
- Cross-paper citation network analysis

### Batch Export Enhancements
- Export filtered subsets (by category, date range, quality score)
- Custom export templates
- EndNote XML export format

## v0.0.1 (Initial Release) - 2026-06-11

See [CHANGELOG.md](../CHANGELOG.md) for the complete release notes.

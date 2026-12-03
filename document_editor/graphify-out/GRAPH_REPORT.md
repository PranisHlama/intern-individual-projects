# Graph Report - document_editor  (2026-12-03)

## Corpus Check
- Corpus is ~8,961 words - fits in a single context window. You may not need a graph.

## Summary
- 199 nodes · 326 edges · 14 communities (4 shown, 10 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 6 edges (avg confidence: 0.83)
- Token cost: 54,667 input · 0 output

## Community Hubs (Navigation)
- ONLYOFFICE Controller
- Shared Controller Helpers
- Frontend Build Toolchain
- Browser Editor Concepts (README)
- Owner-Employee Flow Tests
- ONLYOFFICE Session Tests
- Browser Editor Controller
- DMS File Model

## God Nodes (most connected - your core abstractions)
1. `DocumentEditorController` - 24 edges
2. `TestOwnerEmployeeFlow` - 14 edges
3. `TestOnlyofficeSession` - 9 edges
4. `office_file()` - 9 edges
5. `get_param()` - 8 edges
6. `get_file_binary()` - 8 edges
7. `json_response()` - 8 edges
8. `BrowserEditorController` - 7 edges
9. `DmsFile` - 7 edges
10. `Edit in Browser (Beta) button` - 7 edges

## Surprising Connections (you probably didn't know these)
- `office_file()` --calls--> `io`  [EXTRACTED]
  tests/test_owner_employee_flow.py →   _Bridges community 4 → community 1_

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Browser editor open/edit/save flow** — readme_browser_open_route, readme_browser_content_route, readme_browser_save_route, readme_start_editor_page, readme_server_side_access_checks [EXTRACTED 1.00]
- **Bundled in-browser editors** — readme_superdoc, readme_betteroffice, readme_pdfjs [EXTRACTED 1.00]
- **Save safeguards** — readme_server_side_access_checks, readme_file_signature_validation, readme_checksum_conflict_detection [EXTRACTED 1.00]

## Communities (14 total, 10 thin omitted)

### Community 0 - "ONLYOFFICE Controller"
Cohesion: 0.09
Nodes (4): get_param(), text_response(), DocumentEditorController, get_extension()

### Community 1 - "Shared Controller Helpers"
Cohesion: 0.10
Nodes (4): _asset_version(), get_file_binary(), json_response(), ResConfigSettings

### Community 2 - "Frontend Build Toolchain"
Cohesion: 0.08
Nodes (28): FORMATS, dependencies, @betteroffice/fonts@0.4.2, @betteroffice/pptx@0.5.1, @betteroffice/pptx-react@0.5.1, @betteroffice/xlsx@0.5.1, @betteroffice/xlsx-react@0.5.1, react@19.2.9 (+20 more)

### Community 3 - "Browser Editor Concepts (README)"
Cohesion: 0.10
Nodes (17): BetterOffice 0.5.1 (XLSX/PPTX editor), /document_editor/browser/content/<id> route, browser_editor_layout shared template, BROWSER_EDITORS table (extension -> editor), /document_editor/browser/open/<id> route, /document_editor/browser/save/<id> route, DMS Document Editor (Odoo module), Edit in Browser (Beta) button (+9 more)

## Knowledge Gaps
- **5 isolated node(s):** `@superdoc/docx-engine (proprietary, SuperDoc 2.x)`, `/document_editor/browser/content/<id> route`, `browser_editor_layout shared template`, `BetterOffice import map (editor_templates.xml)`, `PyJWT + requests Python dependencies`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 74 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **10 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `DocumentEditorController` connect `ONLYOFFICE Controller` to `Shared Controller Helpers`?**
  _High betweenness centrality (0.143) - this node is a cross-community bridge._
- **What connects `@superdoc/docx-engine (proprietary, SuperDoc 2.x)`, `/document_editor/browser/content/<id> route`, `browser_editor_layout shared template` to the rest of the system?**
  _5 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `ONLYOFFICE Controller` be split into smaller, more focused modules?**
  _Cohesion score 0.08879492600422834 - nodes in this community are weakly interconnected._
- **Why does `TestOwnerEmployeeFlow` connect `Owner-Employee Flow Tests` to `Shared Controller Helpers`?**
  _High betweenness centrality (0.067) - this node is a cross-community bridge._
- **Should `Shared Controller Helpers` be split into smaller, more focused modules?**
  _Cohesion score 0.09581646423751687 - nodes in this community are weakly interconnected._
- **Why does `TestOnlyofficeSession` connect `ONLYOFFICE Session Tests` to `Shared Controller Helpers`?**
  _High betweenness centrality (0.064) - this node is a cross-community bridge._
- **Should `Frontend Build Toolchain` be split into smaller, more focused modules?**
  _Cohesion score 0.08067226890756303 - nodes in this community are weakly interconnected._
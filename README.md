# <img src="docs/assets/archflow.svg" width="38" height="38" align="absmiddle" alt=""> ArchFlow

**From architectural intent to spatial expression.**

ArchFlow is a proposed web workspace for AI-assisted residential design. Designers and students could trace changes in a generated image back to the original sketch, CAD plan or parametric model.

[Chinese](README.zh-CN.md) · [Workflow](#design-walkthrough) · [Architecture](#system-architecture) · [Research](#research-tracks) · [Roadmap](#roadmap) · [Docs](#repository-guide)

![A courtyard home shown as a floor plan, an axonometric wireframe and a sunlit cutaway with a maple tree.](docs/assets/courtyard-house.png)

*Courtyard house · AI-generated concept study*

> **Phase 2 planning · December 23, 2026**
>
> The [Phase 1 report](docs/management/Phase-01-Report.md) for this software engineering capstone has been merged. Acceptance remains partial pending university verification. The application and experiments are still in planning.

## Design walkthrough

Imagine a student presenting the courtyard house above. The tutor likes the oak facade but asks why a kitchen window has become a door. Did the student move it in the model, or did the image generator invent it?

ArchFlow aims to let the student trace the image back to the exact view, prompt and model variant, then check the opening against a measured drawing. **A generated image can suggest a change. Only a designer can approve an edit to the plan.**

![Proposed workflow. A brief and a model view lead to visual comparisons. A separately calibrated plan goes through geometry review and DXF verification. Both routes keep a version history.](docs/assets/design-workflow.svg)

### Explore the facade

1. **Set the brief.** Record the site, camera, materials and features that must stay fixed. Ask a multimodal model to identify visible openings and check each observation against the source.
2. **Vary one parameter.** In Rhino and Grasshopper, change only the floor-to-floor height between variants A and B. Save the definition, parameters and fixed camera for each export. Test imported SketchUp views separately.
3. **Compare image studies.** Keep variant A, the prompt and the base model fixed. Compare image-to-image generation without spatial guidance, with ControlNet edges and with ControlNet depth. Inspect window positions and the roofline before judging the finish.
4. **Prepare the critique.** Branch from a saved image to explore material, style, lighting or viewpoint. Bring the selected views and annotations into Illustrator, then reopen the layout to check fonts and linked files.

### Check the plan and scene

A perspective image alone cannot establish the width of a doorway. The CAD workflow starts with a floor plan, uses a known dimension to establish scale and checks a second dimension for distortion. Without reliable scale, the drawing stays in pixels.

The designer would confirm which walls contain each door and window, review room boundaries and circulation, then export a layered DXF. Verification includes an internal audit, reading the file back and reopening it in an independent CAD application.

For 3D review, the plan is to check objects, units, axes and materials in **Blender** and **Unreal Engine** separately. A scene can start from its own object list or link back to plan elements by ID. The [information flow](docs/architecture/Information-Flow.md) describes how an approved wall edit would flag older drawings and renders for review.

## System architecture

**Current state.** The [repository audit](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Implementation-Audit.md) found specifications, surveys and planning materials. No application code, API schema, database migrations or runtime dependencies are present. None of the candidate algorithms has implementation or test evidence.

**Proposed system.** A browser workspace would send project-scoped commands to a modular monolith. One worker would handle long-running inference and file exchange. The application would check ownership, version and approval before publishing a change. This keeps edits to a wall, its openings and adjacent rooms in one transaction.

| Layer | Candidate technology | What ArchFlow would own |
| --- | --- | --- |
| Workspace | TypeScript and Vue | Selection, snapping, overlays and undo history |
| Application and worker | Python and FastAPI, model and file adapters | Typed operations, model capability checks, retries and validation |
| Storage | SQLite and private files | Version history, project isolation and reproducible run records |

The stack is under review. See the [system context and ten modules](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Target-Architecture.md), [domain model and CAD exchange](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Spatial-Model.md) and [design and agent workflows](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/workflows/Design-and-Agent.md). An assistant could propose a typed operation. It would have no direct write access to drawings.

## Research tracks

The three required application extensions are **CAD editing, 3D scene generation and a design learning assistant**. A single doorway illustrates how the [three research tracks](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/research/Research-Roadmap.md) fit together.

![Proposed workflow for one doorway. Identify two connected rooms, flag a wall that blocks the passage, then review the corrected 3D model.](docs/assets/research-tracks.svg)

1. **Understand space.** Align drawings, model views and words. The proposed Architectural Spatial Graph (ASG) would present geometry, semantics, relationships, constraints, uncertainty and sources as a read-only view of a versioned plan.
2. **Preserve constraints.** The priority is to match generated structures to the reference, locate violations and test local repair. A model must support the requested edit. Every correction would face the same checks again.
3. **Keep the design editable.** Convert approved changes into CAD and 3D objects, recompute affected relationships and track human decisions across versions.

[Core algorithm diagrams](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Core-Algorithms.md) · [23 candidate algorithms](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/research/Algorithm-Specifications.md) · [Six priority packages and prior work](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/research/Contribution-Matrix.md)

Advanced confidence calibration and adaptive agent optimization remain deferred. The first study planned for Track 2 concerns openings in residential floor plans.

### Is that gap a door or a broken wall?

The three gaps below have the same width. A rule that joins nearby endpoints could repair a broken wall and seal a real doorway in the same operation.

![Illustrative wall fragments of equal gap width. Keep an opening with a door swing, propose a repair when a reference shows a continuous wall, and defer when evidence is missing.](docs/assets/door-or-gap.svg)

The [proposed geometry study](docs/research/Geometry-Study.md) compares the original plan, distance-based snapping and a method that also considers wall direction, opening symbols and connections between rooms. One comparison adds an opening-symbol check to the distance rule. Another removes the option to defer uncertain cases, so the study can distinguish better decisions from fewer decisions.

The key test is whether the method seals fewer real doorways **at comparable repair rates and levels of automation**. The study would also track distorted angled walls, openings attached to the wrong wall and time spent on manual review.

## Evaluation and reproducibility

The [experiment protocol](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/research/Evaluation-Framework.md) groups derivatives of the same plan together, separates development from held-out samples and records model versions, permissions, failures and manual edits. No project benchmark scores are available.

| Question | Planned test |
| --- | --- |
| Does spatial guidance preserve the design? | Measure misplaced openings and outline drift in the three matched runs above. Run a separate blind comparison of GPT Image, Nano Banana and Stable Diffusion using the same brief. Record failed attempts. |
| Can a designer find and undo an unintended edit? | Compare static files with linked web views of the source, plan and scene. Measure time to locate the change, mismatched objects and whether undo restores the prior version. |
| Can students explain their design decisions? | A proposed **Coze** assistant would cite approved resources, help draft prompts and offer feedback during design. With study approval, use comparable tasks and anonymous scoring. Record self, peer and instructor assessments separately. |

Geometry repair and linked browser editing are research candidates. The core web workspace, CAD exchange, 3D scene work and learning assistant remain in the [project scope](docs/requirements/Project-Scope.md) regardless of the outcome of those studies.

## Roadmap

The project runs from **November 2, 2026 to May 9, 2027**. The [first ten weeks](docs/requirements/Weekly-Coverage.csv) contain 33 tasks linked directly to 40 requirements. The other 32 requirements still need confirmed dates. The table shows the intended sequence.

| Weeks | Focus | Evidence to review |
| --- | --- | --- |
| 1–2 | Requirements and research | [Baseline](docs/requirements/Requirements-Baseline.md), surveys and [partial acceptance record](docs/management/Phase-01-Acceptance.md) |
| 3–4 | Compare models and design the system | Matched trials, structured prompts, architecture and technology choices |
| 5–6 | Build the web workspace | Project isolation, uploads, previews, task history, model adapters and reusable templates |
| 7–8 | Iterate from model views | Separate Rhino and SketchUp trials, saved versions, recovery and cross-model comparisons |
| 9–10 | Link parameters to images | Traceable Grasshopper variants, spatial control experiments and material, style and lighting studies |

The [parallel delivery plan](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Plan.md) estimates five design and research deliverables before January 4, 2027. Completing all ten weeks by that internal target is unlikely. The baseline projects February 25 for weeks 3–10 and April 22 for required work and defense preparation. The full-scope scenario reaches May 14, five days past the project end. **These are forecasts awaiting approval.**

- **Before development** · [Start criteria](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Start.md) · [Work packages and ownership](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Packages.csv) · [Early feasibility checks](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-PoC.md) · [Resource gates](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Gates.md) · [Risk register](docs/management/Risk-Register.md)
- **Review the schedule** · [30 tasks](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Schedule.csv) · [Dependencies](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-DAG.md) · [Scenarios](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Forecast.csv) · [Capacity calculations](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Replay.md) · [Review checklist](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/management/Phase-02-Review.md)

Development, model downloads, paid calls and classroom data collection still require separate approval.

## Getting started

Open the [requirements and evidence map](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/requirements/Architecture-Traceability.md) to see which work is required, proposed or deferred. To inspect the merged baseline locally, use Git and a Markdown viewer. Draft documents are available on their respective review branches.

```sh
git clone https://github.com/flaggielover/ArchFlow.git
cd ArchFlow
git status --short --branch
git ls-files
```

**Configuration and testing.** Reading the documents requires no API keys, environment variables or model downloads. There is no application setup, test runner or CI pipeline yet. For a documentation change, run `git diff --check`, follow the relative links and render the Mermaid blocks. These checks do not validate a product integration.

## Repository guide

Start with the [Phase 1 report](docs/management/Phase-01-Report.md) for the project rationale. Most supporting documents are in Simplified Chinese. You can read the Markdown and CSV files directly on GitHub without installing any software.

| Collection | What is inside |
| --- | --- |
| [Requirements](docs/requirements/) | [72 requirements](docs/requirements/Requirements-Traceability-Matrix.csv) mapped to [29 use cases](docs/requirements/Use-Cases.md), with [domain analysis](docs/requirements/Domain-Analysis.md) and [acceptance criteria](docs/requirements/Functional-Requirements.md). The baseline marks 59 for required coverage, 9 pending confirmation and 4 as research candidates. |
| [Architecture](docs/architecture/) | [System design](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Phase-02-Architecture.md) and [data flow](docs/architecture/Information-Flow.md) from the browser through project storage, background tasks and model adapters to professional tools. |
| [Research](docs/research/) | A [review](docs/research/Literature-Review.md) covering [36 papers](docs/research/Literature-Library.csv) with [BibTeX](docs/research/References.bib), [28 technology options](docs/research/Technology-Survey.md) and a [survey](docs/research/Open-Source-Landscape.md) of [62 public repositories](docs/research/Project-Evaluation-Matrix.csv) plus 7 commercial products. See the [evidence review](docs/research/Evidence-Review.md) for limitations. |
| [Project records](docs/management/) | [Source register](docs/management/Source-Register.md), [execution log](docs/management/Phase-01-Execution-Log.md) and [acceptance record](docs/management/Phase-01-Acceptance.md). |

**Try tracing one design decision.** Find `W910-04` in the [weekly plan](docs/requirements/Weekly-Coverage.csv), follow `R18a` in the [requirements matrix](docs/requirements/Requirements-Traceability-Matrix.csv), then read `UC24` in the [use cases](docs/requirements/Use-Cases.md). Together they specify how a reviewer should trace an image back to its Grasshopper parameters and detect a control image from the wrong variant.

## Third-party dependencies and limits

The [license review](https://github.com/flaggielover/ArchFlow/blob/23687e88063cafe8e0750f7a1873c848e0344f19/docs/architecture/Implementation-Audit.md) links to candidate source licenses at specific revisions. General geometry operations, DXF codecs, foundation model inference and professional rendering remain external capabilities. Model weights, design assets, data and hosted services each require separate clearance.

ArchFlow targets residential design exploration and teaching. Structural safety checks, construction compliance certification and lossless editing of arbitrary DWG files are outside the current scope.

## License

The repository is public. No open-source license has been granted. Follow the [collaboration rules](AGENTS.md) and use the [evidence review template](.github/ISSUE_TEMPLATE/evidence.md) to report discrepancies. Keep original university records, private drawings, credentials and personal data out of the repository.

# Thesis Status

## Thesis Info
- **Title:** Design and Prototype-Based Evaluation of an Agnostic Data Layer for Industrial Metaverse Applications: Integration and Harmonization of Heterogeneous Industrial Data Sources
- **University:** Hochschule Emden, Germany (Master's in Industrial Informatics)
- **Internship:** Schaeffler, Digitalization department
- **Registration:** Mid-July 2026
- **Deadline:** 20 weeks after registration (~November 2026)
- **Thesis Argument:** Configuration-driven onboarding rather than pipeline modification

## Technology Stack
- NVIDIA Isaac Sim / Omniverse extension (schaeffler.machinekpi)
- Azure Data Services: ADX, Synapse, ADLS, ADF
- KQL / PySpark data engineering
- OpenUSD / USDA pipeline (pipeline_3dx_to_omniverse.py, ~2500 lines)
- Power BI (H2DB - Live Historisch report)
- Source systems: ALDS, CTL, DAP, SMB, PCO, ProConnect, SDS, WAGO

## Current Status

### DONE
- QueryRegistry metadata table design in ADX 
- KQL join patterns verified for all 8 source tables
- Isaac Sim extension — working POC (equipment click → config-driven routing)
- OAuth device-code flow via connector.py (urllib only, no pip)
- PySpark ALDS pipeline (ALDS_InitialLoad_Parquet) —
- Multi-source ADX architecture identified (5 source systems use different IDs for same machine)

### IN PROGRESS
- [Update this section each evening]

### NOT STARTED
- Thesis document writing
- Formal evaluation chapter
- Evaluation criteria definition
- Related work section
- Literature review (partially done, need more on AAS and data harmonization)
- Conclusion / abstract

### BLOCKERS
- Thesis registration (planned mid-July)
- Corporate network blocks PyPI/npm (workaround: urllib-only approach)
-scheduling the biweekly advoce meeting from proffessor

## Research Topics to Track
- Industrial Metaverse data architectures
- IIoT data harmonization
- OpenUSD in manufacturing / Digital Twin
- Configuration-driven vs pipeline-driven data integration
- NVIDIA Omniverse for industrial applications

---

## Daily Log
<!-- Add entries here each evening. Format: -->
<!-- ### YYYY-MM-DD -->
<!-- - What I did today -->
<!-- - Any blockers or decisions made -->
<!-- - What I plan to do tomorrow -->

### 2026-06-17
- [20:06] I did the prototype like created the metadata query table and connected to Issac sim through extension 
Need to align it properly for the schema

### 2026-06-18
- [20:18] I moved the metadata database to dedicated server as supervisor suggested. Also scheduled meeting with professor next Wednesday 24 June.

### 2026-06-19
- [19:42] Today I had the weekly meeting with supervisor and talked regarding the possible semantics modeling , thought about metadata config table and knowledge graph . Also shown him the current prototype. Looked into current nats structure. That’s it

### 2026-06-21
- [19:22] Off day today. Nothing much

### 2026-06-23
- [19:53] I made the sample presentation for tomorrow’s meeting with professor. Read some articles. Talked regarding architecture with supervisor

### 2026-06-24
- [19:38] Had meetinf with professor, didn't went very well . But got some inputs regarding how to do literature review and all, for the next meeting we could pinpoint to specific.task and talk about that

### 2026-07-01
- [19:45] Today I made summary of many research paper around 20 I would say 
And arranged it properly 
Tommorow I have a meeting with one of the data governance and architect guy

### 2026-07-28
- [19:15] Hey to be an update, I did my thesis registered officially on June 16

### 2026-08-04
- [19:23] Hi, so I have successful ladies for my thesis and I received the confirmation from the examination and my last day to submit. My day is December 3 so keep it in mind and plan accordingly so I want to finish my work mostly by the mid of because I have to plan the presentation and all those steps in the company after that so I have to finish almost by the mid of November yeah so mostly like that so at the moment I have almost finished my literature review I made a presentation to showcase my literature review to my professor tomorrow and I also I am planning to implement this walking prototype in the assure sign ups, so I built with the bronze layer of the medallion art combining the next and now I need to build a gold silver and also prefer preferably to the serving layer

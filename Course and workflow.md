# How to explain the Nablus coffee-shop pilot

**Research question.** Which parts of the Nablus pilot area deserve a field visit for a student-oriented coffee shop, given the streets, universities, buildings and competing cafés recorded on public maps?

GIS means geographic information system. It lets us compare records that have a location. Imagine a transparent sheet for each type of feature. A café may be a point, a street a line and a building or campus a polygon with an outline. Putting the sheets on the same map lets us measure how far one feature is from another. A *candidate* is an area to investigate. Selecting an actual shop would also require information about rent, premises, permission to operate and customers.

## The professor’s workflow applied to this project

The five steps below follow *SpattialAnalysisProcess(1).pptx*, slides 3–7. The two uploaded copies of this deck have identical file contents.

| Course step | What it means for our pilot |
|---|---|
| 1. Frame the question | Define the intended customer and the decision. The student group needs a shortlist for surveying potential locations. A street corner popular with students may serve a different market from a family café. |
| 2. Understand the data | Identify the date, extent, feature type and attribute used for each layer. Road geometry shows where a mapped street runs. A café tag records a contributor’s classification. A campus boundary alone cannot tell us which gate students use. |
| 3. Choose a method | Write down why each criterion should increase or decrease priority. Proximity to a campus may improve access to customers. More cafés nearby may mean competition, or an established café district. Treat these as hypotheses. |
| 4. Process the data | Use the same coordinate system for distance measurements and the same study extent for candidate comparisons. A buffer includes locations within a chosen distance. An intersection finds shared locations between layers. A distance query measures the separation directly. |
| 5. Evaluate the results | Read the map alongside the counts. Check how many locations pass each rule, inspect borderline cases, vary one distance or weight at a time, and compare the shortlist to field observations. Keep a record of exclusions and missing evidence. |

Slide 12 of the same deck asks students to choose a **school site in Nablus**. The school should be near built-up or residential areas and local roads, and separated from existing schools and major roads. This gives us the structure of a site-selection question. For a student café, we need a business-specific reason for each distance or road-class rule. Slide 9 explains the value of saving a model so that parameters can be changed and the procedure repeated.

## How the coffee-shop question adapts the ice-cream exercise

*Advanced_PostGIS_Lesson4(2).pptx*, slides 2 and 5–7, starts with eligible counties, then filters cities by their attributes, distance to an interstate and distance to recreation. Slides 16–20 show how the intermediate queries fit together. The teaching example is a sequence of hard filters. In the coffee-shop pilot, distinguish an eligibility rule, which can exclude a location, from a preference, which can change its position in a ranking. A weighted ranking would be an extension of the course example. The example’s thresholds, US coordinate systems and grading breakdown belong to the original exercise.

| Course reference | What to demonstrate during the review |
|---|---|
| Lesson 4 deck, slides 9–14 | Inspect geometry type, validity and coordinate reference system (CRS). A CRS describes how coordinates locate a feature on Earth. Transform longitude and latitude to a suitable projected CRS before measuring in metres. Setting the CRS label alone does not convert the numbers. |
| Lesson 4 deck, slides 15–20 and 23 | A SQL view stores the query defining one stage. Keep candidate IDs, distances and counts so someone can see why a candidate passed. A spatial join can produce several matches for one site. Use unique candidate IDs when counting survivors. |
| *Spatial_Indexing_Teaching_Version(1).pptx*, slides 15–18; *Spatial Database Queries_Final_Pdf(1).pdf*, p. 15 | GiST is a spatial index which can narrow the search. The exact predicate checks the geometries. Explain whether a feature just touching a boundary should count. |
| Lesson 4 deck, slides 23 and 26 | Road proximity and actual access are separate measurements. Check entrances, pedestrian crossings, street gradients, stairs and operating cafés on site. Keep observations dated. |

The uploaded *Example 11(1).zip* contains exercise shapefiles for buildings, roads, land use, cisterns and sewage. The archive includes projection files for cisterns and sewage, but none for roads, buildings or land use. The archive listing alone does not establish a Nablus location, so its layers have been treated as course examples. The uploaded worksheet image (p. 4) also illustrates raster functions and zonal statistics, which could support a later terrain extension.

## Two optional sources and what they can support

**Population — table retrieved and checked.** The Palestinian Central Bureau of Statistics published its 2017–2026 locality projections on 30 May 2021. We retrieved table 698 and kept the city and governorate rows in `PCBS Nablus locality projection.csv`. For mid-2026, the Nablus locality row (code 150920) gives **184,152** people and the whole governorate row gives **455,752**. These are projections. The locality value provides background and cannot distinguish two coffee-shop sites within the same locality. Assigning the total uniformly to individual buildings would imply a density pattern the table does not measure. Accessed 5 December 2026. [PCBS published table](https://www.pcbs.gov.ps/en/statistics/?selectedItemId=db2e164c-1778-4502-80ab-1b483cc5b500&tableCategory=collapse5141&table_id=698&tabletype=1) · [Machine-readable table](https://www.pcbs.gov.ps/Statistics/LoadStatisticsTable?table_id=698&culture=en)

**Terrain — source verified, analysis pending.** USGS offers SRTM 1 Arc-Second Global elevation data, acquired in 2000 with approximately 30 m spacing. EarthExplorer requires free registration for downloads. A later extension could download the Nablus tile, check its coverage and missing cells, reproject to metric units, calculate slope, then summarize slope by candidate area. A 30 m terrain cell cannot resolve an individual staircase or storefront entrance. No SRTM elevations or slope scores were used for this milestone. [USGS dataset](https://www.usgs.gov/centers/eros/science/usgs-eros-archive-digital-elevation-shuttle-radar-topography-mission-srtm) · [USGS download guidance](https://www.usgs.gov/faqs/where-can-i-get-global-elevation-data)

## Questions to be ready for

- **Why use a grid or zones?** A reusable set of comparison locations gives each candidate the same tests. Its centre and size affect the resulting distances, particularly close to a threshold. A high-priority area still needs a search for available premises.
- **Does “near a university” prove there are customers?** It is a proxy for a possible customer base. To test it, count passers-by at the actual entrances and on candidate streets at comparable times on multiple teaching days.
- **What if a café is missing from the map?** The measured distance to the nearest competitor may be too large. Visit selected streets and verify competitor presence, opening status and duplicate listings before interpreting a gap.
- **What should we ask the professor?** Ask whether the next submission should emphasize a transparent pass/fail shortlist like Lesson 4, or compare that shortlist with a weighted ranking. Show the measured inputs so either version can be evaluated.

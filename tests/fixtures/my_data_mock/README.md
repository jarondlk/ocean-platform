# Mock eDNA files

**Everything here is invented.** No sample, date, count or place is real, and none of it may be loaded as OCEAN data.

`make.py` writes one made-up survey (six water samples at two places, one negative control, four fish) in seven common
layouts. Uploading any of the first seven to *My data* must give the same result, so they show whether a layout is read
correctly. The eighth holds mistakes that must be explained to the person. Choose "Japan time" when trying them.

They imitate documented layouts and are not a substitute for real files. Checked against documentation: Darwin Core terms
(GBIF's guide to DNA-derived data), the rank columns of DADA2's tutorial, and the taxonomy column of a BIOM text export.
From general knowledge only: BIOM's `#OTU ID` line, the `d__` rank prefixes, and the laboratory and R tables. The MiFish
pipeline's own result tables are not covered.

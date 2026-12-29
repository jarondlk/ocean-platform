# Mock eDNA files

**Everything here is invented.** No sample, date, count or place is real, and none of it may be loaded as OCEAN data.

`make.py` writes one made-up survey (six water samples at two places, one negative control, four fish) in eight common
layouts (1 to 7 and 9). Uploading any of them to *My data* must give the same result, so they show whether a layout is read
correctly. Number 8 holds mistakes that must be explained to the person. Choose "Japan time" when trying them.

It also writes the same survey as a folder from the ANEMONE database, in `10-anemone-folder`: one folder for each sample, with
the columns recorded in `data_contracts/anemone_mifish.json`. Choose it with "Choose folder".

`11-loggers` holds invented records of two temperature loggers at the survey's two places, for the same weeks: OCEAN's template, one
logger's record as HOBOware exports it (in °C and in °F, without a site: name it "Mock Bay"), and a file with mistakes. In the HOBO files
the first five readings are of a logger still in the air, which the check points out.

They imitate documented layouts and are not a substitute for real files. Checked against documentation: Darwin Core terms
(GBIF's guide to DNA-derived data), the rank columns of DADA2's tutorial, and the taxonomy column of a BIOM text export.
From general knowledge only: BIOM's `#OTU ID` line, the `d__` rank prefixes, and the laboratory and R tables. The HOBOware export follows public
descriptions of its files; no real one has been tried. The MiFish
pipeline's own result tables are not covered.

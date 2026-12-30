"""Protocol fields and taxon keys of canonical eDNA rows."""
import json

from preprocessing.edna_taxonomy import ANALYSIS_RANKS, resolved_lineage

RANKS = ANALYSIS_RANKS


def metadata(row):
    value = row.get('raw_metadata_json') or {}
    return json.loads(value) if isinstance(value, str) else value


def protocol(assay):
    fields = {k: assay.get(k) for k in ('target_gene', 'primer_set', 'sequencing_method', 'library_layout')}
    fields['pcr'] = {k: v for k, v in metadata(assay).items() if k.lower().startswith('pcr')}
    return fields


def taxon_key(row, rank):
    lineage = resolved_lineage(row)
    if rank not in lineage:
        return None
    return tuple((k, lineage.get(k, '')) for k in RANKS[:RANKS.index(rank) + 1])

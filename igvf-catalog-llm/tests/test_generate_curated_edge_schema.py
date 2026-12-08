import json
import sys
from pathlib import Path

# tests/ -> igvf-catalog-llm/ -> repo root
ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from generate_curated_edge_schema import (  # noqa: E402
    build_curated_schema,
    default_github_ref,
    discriminator_fields_for,
    parse_edge_schema_file,
)

FIXTURES = Path(__file__).parent / 'fixtures' / 'edge_schemas'


def test_skips_edges_base():
    assert parse_edge_schema_file(FIXTURES / 'edges.base.json') is None


def test_ontology_terms_collection_is_one_subtype_per_schema_file():
    subtype = parse_edge_schema_file(
        FIXTURES / 'ontology_terms_ontology_terms.Ontology.json'
    )
    assert subtype['db_collection_name'] == 'ontology_terms_ontology_terms'
    assert subtype['discriminators']['source'] == ['Ontology']


def test_parse_asb_subtype_discriminators():
    subtype = parse_edge_schema_file(FIXTURES / 'variants_proteins.ASB.json')
    assert subtype['db_collection_name'] == 'variants_proteins'
    assert subtype['discriminators'] == {
        'method': ['ADASTRA'],
        'source': ['ADASTRA'],
        'label': ['allele-specific binding'],
    }
    assert 'required' not in subtype
    prop_names = {prop['name'] for prop in subtype['properties']}
    assert 'motif_fc' in prop_names
    assert 'method' in prop_names


def test_genes_genes_discriminators_are_source_only():
    assert discriminator_fields_for('genes_genes') == ('source',)
    subtype = parse_edge_schema_file(FIXTURES / 'genes_genes.Coxpresdb.json')
    assert subtype['discriminators'] == {'source': ['CoXPresdb']}


def test_build_curated_schema_keeps_single_subtype(tmp_path):
    curated = build_curated_schema(FIXTURES, source='fixtures')
    # variants_proteins (2), genes_genes (2), variants_genes (1),
    # transcripts_proteins (1), ontology_terms_ontology_terms (2)
    assert curated['collection_count'] == 5
    assert curated['schema_count'] == 8
    ontology = curated['collections']['ontology_terms_ontology_terms']
    assert len(ontology['subtypes']) == 2
    variants_genes = curated['collections']['variants_genes']
    assert variants_genes['from_collections'] == ['variants']
    assert variants_genes['to_collections'] == ['genes']
    transcripts_proteins = curated['collections']['transcripts_proteins']
    assert transcripts_proteins['from_collections'] == [
        'transcripts', 'mm_transcripts',
    ]
    assert transcripts_proteins['to_collections'] == ['proteins']

    variants_proteins = curated['collections']['variants_proteins']
    assert len(variants_proteins['subtypes']) == 2
    for subtype in variants_proteins['subtypes']:
        assert set(subtype['discriminators']) <= {'method', 'source', 'label'}
        assert 'required' not in subtype

    genes_genes = curated['collections']['genes_genes']
    assert len(genes_genes['subtypes']) == 2
    for subtype in genes_genes['subtypes']:
        assert list(subtype['discriminators'].keys()) == ['source']


def test_cli_writes_output(tmp_path):
    output = tmp_path / 'curated.json'
    from generate_curated_edge_schema import main

    assert main(['--schemas-dir', str(FIXTURES), '--output', str(output)]) == 0
    data = json.loads(output.read_text())
    assert 'variants_proteins' in data['collections']
    assert 'genes_genes' in data['collections']
    assert 'variants_genes' in data['collections']
    assert 'transcripts_proteins' in data['collections']
    assert 'ontology_terms_ontology_terms' in data['collections']
    assert data['schema_count'] == 8


def test_default_github_ref_uses_env(monkeypatch):
    monkeypatch.delenv('IGVF_CATALOG_SCHEMA_REF', raising=False)
    assert default_github_ref() == 'dev'
    monkeypatch.setenv('IGVF_CATALOG_SCHEMA_REF', 'main')
    assert default_github_ref() == 'main'

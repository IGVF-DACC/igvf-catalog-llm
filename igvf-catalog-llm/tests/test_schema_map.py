import json
from unittest.mock import Mock, patch

import pytest

from app import _load_curated_edge_schema_for_map, app, limiter
from schema_map import build_schema_map


@pytest.fixture
def client():
    app.config['TESTING'] = True
    limiter.enabled = False
    with app.test_client() as test_client:
        yield test_client
    limiter.enabled = True


def _document(name, properties=None, example_document=None):
    entry = {
        'collection_name': name,
        'collection_type': 'document',
        'document_properties': properties or [],
    }
    if example_document is not None:
        entry['example_document'] = example_document
    return entry


def _edge(name):
    return {
        'collection_name': name,
        'collection_type': 'edge',
    }


def _graph_schema(edge_definitions, collections):
    return {
        'Graph Schema': [{
            'graph_name': 'igvf',
            'edge_definitions': edge_definitions,
        }],
        'Collection Schema': collections,
    }


def _edge_ids(result):
    return [edge['id'] for edge in result['edges']]


def test_edge_definitions_become_directed_links():
    schema = _graph_schema(
        [{
            'edge_collection': 'variants_genes',
            'from_vertex_collections': ['variants'],
            'to_vertex_collections': ['genes'],
        }],
        [
            _document('variants'),
            _document('genes'),
            {
                'collection_name': 'variants_genes',
                'collection_type': 'edge',
            },
        ],
    )

    result = build_schema_map(schema)

    assert result['edges'] == [{
        'id': 'variants_genes::variants::genes',
        'source': 'variants',
        'target': 'genes',
        'collection': 'variants_genes',
        'label': 'variants_genes',
        'organism': 'human',
        'subtypes': [],
    }]
    by_id = {node['id']: node for node in result['nodes']}
    assert by_id['variants']['label'] == 'variants'
    assert by_id['variants']['shape'] == 'round-hexagon'
    assert by_id['variants']['color'] == '#f3c6c0'
    assert by_id['genes']['shape'] == 'hexagon'
    assert by_id['genes']['color'] == '#8fceae'


def test_self_loop():
    schema = _graph_schema(
        [{
            'edge_collection': 'genes_genes',
            'from_vertex_collections': ['genes'],
            'to_vertex_collections': ['genes'],
        }],
        [_document('genes')],
    )

    result = build_schema_map(schema)

    assert _edge_ids(result) == ['genes_genes::genes::genes']
    assert result['edges'][0]['source'] == 'genes'
    assert result['edges'][0]['target'] == 'genes'


def test_several_from_to_pairs_share_a_label():
    schema = _graph_schema(
        [{
            'edge_collection': 'studies_variants',
            'from_vertex_collections': ['studies', 'files'],
            'to_vertex_collections': ['variants', 'genes'],
        }],
        [_document('studies'), _document('variants')],
    )

    result = build_schema_map(schema)

    assert _edge_ids(result) == [
        'studies_variants::studies::variants',
        'studies_variants::studies::genes',
        'studies_variants::files::variants',
        'studies_variants::files::genes',
    ]
    assert {edge['label'] for edge in result['edges']} == {'studies_variants'}
    assert {node['id'] for node in result['nodes']} >= {
        'studies', 'variants', 'files', 'genes',
    }
    files = next(node for node in result['nodes'] if node['id'] == 'files')
    assert files['shape'] == 'ellipse'
    assert files['color'] == '#c5ced6'
    assert files['properties'] == []


def test_method_values_describe_the_relationship():
    schema = _graph_schema(
        [{
            'edge_collection': 'variants_genes',
            'from_vertex_collections': ['variants'],
            'to_vertex_collections': ['genes'],
        }],
        [
            _document('variants'),
            _document('genes'),
            _edge('variants_genes'),
        ],
    )
    curated = {
        'collections': {
            'variants_genes': {
                'collection_name': 'variants_genes',
                'subtypes': [
                    {
                        'discriminators': {
                            'method': ['eQTL'],
                            'label': ['eQTL'],
                        },
                        'properties': [
                            {
                                'name': '_from',
                                'example': 'proteins/should-not-win',
                            },
                            {
                                'name': '_to',
                                'example': 'transcripts/should-not-win',
                            },
                            {
                                'name': 'name',
                                'enum': ['modulates expression of'],
                            },
                        ],
                    },
                    {
                        'discriminators': {'label': ['GWAS']},
                        'properties': [
                            {'name': 'name', 'enum': ['associated with']},
                        ],
                    },
                    {
                        'properties': [
                            {'name': 'name', 'enum': ['regulates']},
                        ],
                    },
                    {
                        'properties': [
                            {'name': 'name', 'enum': ['linked to']},
                        ],
                    },
                ],
            },
        },
    }

    result = build_schema_map(schema, curated)
    assert len(result['edges']) == 1
    edge = result['edges'][0]

    assert edge['source'] == 'variants'
    assert edge['target'] == 'genes'
    assert edge['label'] == 'eQTL'
    assert edge['subtypes'][0]['name'] == ['modulates expression of']
    assert edge['subtypes'][0]['method'] == ['eQTL']
    assert edge['subtypes'][0]['label'] == ['eQTL']
    assert edge['subtypes'][1]['label'] == ['GWAS']
    assert 'example_edge' not in edge


def test_source_used_when_method_is_missing():
    schema = _graph_schema(
        [{
            'edge_collection': 'complexes_proteins',
            'from_vertex_collections': ['complexes'],
            'to_vertex_collections': ['proteins'],
        }],
        [
            _document('complexes'),
            _document('proteins'),
            _edge('complexes_proteins'),
        ],
    )
    result = build_schema_map(schema, {
        'collections': {
            'complexes_proteins': {
                'subtypes': [
                    {
                        'discriminators': {'source': ['EBI']},
                        'properties': [
                            {'name': 'name', 'enum': ['contains']},
                        ],
                    },
                    {'discriminators': {'source': ['IGVF']}},
                ],
            },
        },
    })
    assert result['edges'][0]['label'] == 'EBI, IGVF'


def test_self_interaction_collections_use_source():
    schema = _graph_schema(
        [
            {
                'edge_collection': 'genes_genes',
                'from_vertex_collections': ['genes'],
                'to_vertex_collections': ['genes'],
            },
            {
                'edge_collection': 'proteins_proteins',
                'from_vertex_collections': ['proteins'],
                'to_vertex_collections': ['proteins'],
            },
            {
                'edge_collection': 'mm_genes_mm_genes',
                'from_vertex_collections': ['mm_genes'],
                'to_vertex_collections': ['mm_genes'],
            },
        ],
        [
            _document('genes'),
            _document('proteins'),
            _document('mm_genes'),
            _edge('genes_genes'),
            _edge('proteins_proteins'),
            _edge('mm_genes_mm_genes'),
        ],
    )
    result = build_schema_map(schema, {
        'collections': {
            'genes_genes': {
                'subtypes': [{
                    'discriminators': {'source': ['BioGRID']},
                    'properties': [
                        {'name': 'method', 'enum': ['synthetic lethality']},
                    ],
                }],
            },
            'proteins_proteins': {
                'subtypes': [{
                    'discriminators': {
                        'method': ['two hybrid'],
                        'source': ['IntAct'],
                        'label': ['two hybrid', 'coimmunoprecipitation'],
                    },
                }],
            },
            'mm_genes_mm_genes': {
                'subtypes': [{
                    'discriminators': {
                        'method': ['synthetic lethality (sensu BioGRID)'],
                        'source': ['BioGRID'],
                    },
                }],
            },
        },
    })
    by_collection = {edge['collection']: edge for edge in result['edges']}
    assert by_collection['genes_genes']['label'] == 'BioGRID'
    assert by_collection['proteins_proteins']['label'] == 'IntAct'
    assert by_collection['mm_genes_mm_genes']['label'] == 'BioGRID'
    assert by_collection['genes_genes']['subtypes'][0]['method'] == []
    assert by_collection['proteins_proteins']['subtypes'][0]['method'] == []
    assert by_collection['proteins_proteins']['subtypes'][0]['label'] == []
    assert by_collection['mm_genes_mm_genes']['subtypes'][0]['method'] == []
    assert by_collection['genes_genes']['subtypes'][0]['source'] == [
        'BioGRID',
    ]


def test_genes_genes_biogrid_uses_source_and_other_sources_use_method():
    schema = _graph_schema(
        [{
            'edge_collection': 'genes_genes',
            'from_vertex_collections': ['genes'],
            'to_vertex_collections': ['genes'],
        }],
        [_document('genes'), _edge('genes_genes')],
    )
    result = build_schema_map(schema, {
        'collections': {
            'genes_genes': {
                'subtypes': [
                    {
                        'discriminators': {'source': ['COXPRESdb']},
                        'properties': [
                            {'name': 'method', 'enum': ['COXPRESdb']},
                        ],
                    },
                    {
                        'discriminators': {'source': ['BioGRID']},
                        'properties': [{
                            'name': 'method',
                            'enum': [
                                'synthetic lethality (sensu BioGRID)',
                            ],
                        }],
                    },
                    {
                        'discriminators': {'source': ['IGVF']},
                        'properties': [
                            {'name': 'method', 'enum': ['Perturb-seq']},
                        ],
                    },
                ],
            },
        },
    })
    edge = result['edges'][0]
    assert edge['label'] == 'COXPRESdb, BioGRID, Perturb-seq'
    assert edge['subtypes'][0]['method'] == ['COXPRESdb']
    assert edge['subtypes'][1]['method'] == []
    assert edge['subtypes'][1]['source'] == ['BioGRID']
    assert edge['subtypes'][2]['method'] == ['Perturb-seq']


def test_ontology_terms_edges_use_one_relationship_label():
    schema = _graph_schema(
        [{
            'edge_collection': 'ontology_terms_ontology_terms',
            'from_vertex_collections': ['ontology_terms'],
            'to_vertex_collections': ['ontology_terms'],
        }],
        [_document('ontology_terms'), _edge('ontology_terms_ontology_terms')],
    )
    result = build_schema_map(schema, {
        'collections': {
            'ontology_terms_ontology_terms': {
                'from_collections': ['ontology_terms'],
                'to_collections': ['ontology_terms'],
                'subtypes': [{
                    'schema_file': (
                        'ontology_terms_ontology_terms.Ontology.json'
                    ),
                    'discriminators': {
                        'source': ['GO', 'HPO', 'UBERON'],
                        'method': [None],
                    },
                    'properties': [{
                        'name': 'name',
                        'enum': ['subclass', 'part of'],
                    }],
                }],
            },
        },
    })
    edge = result['edges'][0]
    assert edge['label'] == 'Ontology Relationship'
    assert edge['source'] == 'ontology_terms'
    assert edge['target'] == 'ontology_terms'
    assert edge['subtypes'][0]['name'] == ['subclass', 'part of']
    assert edge['subtypes'][0]['source'] == ['GO', 'HPO', 'UBERON']


def test_example_handle_fallback_when_graph_schema_empty():
    schema = {
        'Graph Schema': [],
        'Collection Schema': [
            _document(
                'variants',
                properties=[
                    {'name': 'spdi', 'type': 'str', 'example': 'NC_1'},
                    {'name': 'rsid', 'type': ['null', 'str']},
                    {'name': 'study_sets', 'type': 'NoneType'},
                ],
                example_document={'spdi': 'NC_1', 'note': 'drop me'},
            ),
            _document('proteins'),
            _document('genes'),
            _document('transcripts'),
            _document('studies'),
            {
                'collection_name': 'variants_proteins',
                'collection_type': 'edge',
                'edge_properties': [
                    {'name': '_from', 'type': 'str'},
                    {'name': '_to', 'type': 'str'},
                ],
            },
            {
                'collection_name': 'genes_transcripts',
                'collection_type': 'edge',
                'example_edge': {
                    '_from': 'genes/ENSG00000129696',
                    '_to': 'transcripts/ENST00000443707',
                    'name': 'transcribed to',
                },
                'edge_properties': [
                    {
                        'name': 'label',
                        'type': 'str',
                        'enum': ['transcribed to'],
                    },
                ],
            },
        ],
    }
    curated = {
        'collections': {
            'variants_proteins': {
                'subtypes': [{
                    'properties': [
                        {
                            'name': '_from',
                            'example': 'variants/NC_000001.11:10000:T:A',
                        },
                        {'name': '_to', 'example': 'proteins/ENSP00000493376'},
                        {
                            'name': 'name',
                            'enum': ['allele-specific binding'],
                        },
                    ],
                    'discriminators': {
                        'method': ['ADASTRA'],
                        'source': ['ADASTRA'],
                    },
                }],
            },
        },
    }

    result = build_schema_map(schema, curated)
    by_id = {edge['id']: edge for edge in result['edges']}

    assert set(by_id) == {
        'variants_proteins::variants::proteins',
        'genes_transcripts::genes::transcripts',
    }
    assert by_id['variants_proteins::variants::proteins']['label'] == (
        'ADASTRA'
    )
    assert by_id['genes_transcripts::genes::transcripts']['label'] == (
        'genes_transcripts'
    )

    variants = next(
        node for node in result['nodes'] if node['id'] == 'variants'
    )
    assert variants['properties'] == [
        {'name': 'spdi', 'type': 'str'},
        {'name': 'rsid', 'type': 'str'},
        {'name': 'study_sets', 'type': 'null'},
    ]
    assert 'example_document' not in variants
    assert all('example' not in prop for prop in variants['properties'])
    assert 'studies' not in {node['id'] for node in result['nodes']}


def test_qa_collections_are_omitted():
    schema = _graph_schema(
        [
            {
                'edge_collection': 'proteins_proteins',
                'from_vertex_collections': ['proteins'],
                'to_vertex_collections': ['proteins'],
            },
            {
                'edge_collection': 'proteins_proteins_QA',
                'from_vertex_collections': ['proteins'],
                'to_vertex_collections': ['proteins'],
            },
        ],
        [
            _document('proteins'),
            _document('coding_variants_phenotypes_y2h_QA'),
            {
                'collection_name': 'coding_variants_phenotypes_y2h_QA',
                'collection_type': 'edge',
                'example_edge': {
                    '_from': 'coding_variants/1',
                    '_to': 'phenotypes/2',
                },
            },
        ],
    )

    result = build_schema_map(schema)

    assert {edge['collection'] for edge in result['edges']} == {
        'proteins_proteins',
    }
    assert 'coding_variants_phenotypes_y2h_QA' not in {
        node['id'] for node in result['nodes']
    }
    assert 'phenotypes' not in {node['id'] for node in result['nodes']}


def test_document_collections_without_edges_are_omitted():
    schema = _graph_schema(
        [{
            'edge_collection': 'genomic_elements_biosamples',
            'from_vertex_collections': ['genomic_elements'],
            'to_vertex_collections': ['ontology_terms'],
        }],
        [
            _document('genomic_elements'),
            _document('ontology_terms'),
            _document('studies'),
        ],
    )

    result = build_schema_map(schema)

    assert {node['id'] for node in result['nodes']} == {
        'genomic_elements',
        'ontology_terms',
    }
    elements = next(
        node for node in result['nodes'] if node['id'] == 'genomic_elements'
    )
    assert elements['shape'] == 'round-rectangle'
    assert elements['width'] > elements['height']
    ontology_terms = next(
        node for node in result['nodes'] if node['id'] == 'ontology_terms'
    )
    assert ontology_terms['shape'] == 'pentagon'
    assert ontology_terms['color'] == '#d5c6ea'


def test_examples_fill_edges_missing_from_the_named_graph():
    """Named-graph links stay put. Other edge collections use examples."""
    schema = _graph_schema(
        [{
            'edge_collection': 'genes_genes',
            'from_vertex_collections': ['genes'],
            'to_vertex_collections': ['genes'],
        }],
        [
            _document('genes'),
            _document('variants'),
            {
                'collection_name': 'genes_genes',
                'collection_type': 'edge',
                'example_edge': {
                    '_from': 'proteins/should-not-override',
                    '_to': 'proteins/should-not-override',
                },
            },
            {
                'collection_name': 'variants_genes',
                'collection_type': 'edge',
                'example_edge': {
                    '_from': 'variants/NC_1',
                    '_to': 'genes/ENSG1',
                },
            },
        ],
    )

    result = build_schema_map(schema)
    by_id = {edge['id']: edge for edge in result['edges']}

    assert set(by_id) == {
        'genes_genes::genes::genes',
        'variants_genes::variants::genes',
    }


def test_curated_from_to_collections_draw_every_declared_pair():
    schema = {
        'Graph Schema': [{
            'graph_name': 'test',
            'edge_definitions': [{
                'edge_collection': 'transcripts_proteins',
                'from_vertex_collections': ['mm_transcripts'],
                'to_vertex_collections': ['proteins'],
            }],
        }],
        'Collection Schema': [
            _document('transcripts'),
            _document('mm_transcripts'),
            _document('proteins'),
            {
                'collection_name': 'transcripts_proteins',
                'collection_type': 'edge',
                'example_edge': {
                    '_from': 'mm_transcripts/ENSMUST1',
                    '_to': 'proteins/ENSP1',
                },
            },
        ],
    }
    curated = {
        'collections': {
            'transcripts_proteins': {
                'from_collections': ['transcripts', 'mm_transcripts'],
                'to_collections': ['proteins'],
                'subtypes': [{
                    'discriminators': {'source': ['GENCODE']},
                }],
            },
        },
    }

    result = build_schema_map(schema, curated)

    assert set(_edge_ids(result)) == {
        'transcripts_proteins::transcripts::proteins',
        'transcripts_proteins::mm_transcripts::proteins',
    }
    assert {
        edge['label'] for edge in result['edges']
    } == {'GENCODE'}


def test_genes_transcripts_pairs_human_with_human_and_mouse_with_mouse():
    schema = {
        'Graph Schema': [],
        'Collection Schema': [
            _document('genes'),
            _document('mm_genes'),
            _document('transcripts'),
            _document('mm_transcripts'),
            _edge('genes_transcripts'),
        ],
    }
    curated = {
        'collections': {
            'genes_transcripts': {
                'from_collections': ['genes', 'mm_genes'],
                'to_collections': ['transcripts', 'mm_transcripts'],
                'subtypes': [{
                    'discriminators': {'source': ['GENCODE']},
                }],
            },
        },
    }

    result = build_schema_map(schema, curated)

    assert set(_edge_ids(result)) == {
        'genes_transcripts::genes::transcripts',
        'genes_transcripts::mm_genes::mm_transcripts',
    }


def test_qualifier_follows_its_document_not_every_host_edge():
    schema = {
        'Graph Schema': [],
        'Collection Schema': [
            _document('genes'),
            _document('mm_genes'),
            _document('transcripts'),
            _document('mm_transcripts'),
            _document('genomic_elements'),
            _edge('genes_transcripts'),
            _edge('genes_transcripts_genes'),
            _edge('genes_transcripts_genomic_elements'),
        ],
    }
    curated = {
        'collections': {
            'genes_transcripts': {
                'from_collections': ['genes', 'mm_genes'],
                'to_collections': ['transcripts', 'mm_transcripts'],
                'subtypes': [{
                    'discriminators': {'source': ['GENCODE']},
                }],
            },
            'genes_transcripts_genes': {
                'from_collections': ['genes_transcripts'],
                'to_collections': ['genes'],
                'subtypes': [{
                    'discriminators': {'method': ['MORF screen']},
                }],
            },
            'genes_transcripts_genomic_elements': {
                'from_collections': ['genes_transcripts'],
                'to_collections': ['genomic_elements'],
                'subtypes': [{
                    'discriminators': {'method': ['ATAC-seq']},
                }],
            },
        },
    }

    links = {
        (link['collection'], link['targetEdge'], link['organism'])
        for link in build_schema_map(schema, curated)['edgeLinks']
    }

    human_host = 'genes_transcripts::genes::transcripts'
    assert links == {
        ('genes_transcripts_genes', human_host, 'human'),
        ('genes_transcripts_genomic_elements', human_host, 'human'),
    }


def test_missing_or_empty_curated_collection_is_not_drawn():
    schema = _graph_schema(
        [{
            'edge_collection': 'genes_transcripts',
            'from_vertex_collections': ['genes'],
            'to_vertex_collections': ['transcripts'],
        }],
        [_document('genes'), _document('transcripts')],
    )
    result = build_schema_map(schema, {
        'collections': {
            'genes_transcripts': {
                'from_collections': ['genes'],
                'to_collections': ['transcripts'],
                'subtypes': [{
                    'properties': [
                        {'name': '_from', 'example': 'genes/ENSG1'},
                        {'name': '_to', 'example': 'transcripts/ENST1'},
                    ],
                }],
            },
        },
    })

    assert result['edges'] == []


def test_edge_collection_endpoint_links_the_existing_edge():
    schema = {
        'Graph Schema': [],
        'Collection Schema': [
            _document('variants'),
            _document('ontology_terms'),
            _document('genes'),
            _document('coding_variants'),
            _document('proteins'),
            _edge('variants_diseases'),
            _edge('variants_diseases_genes'),
            _edge('proteins_proteins'),
            _edge('coding_variants_proteins_proteins'),
        ],
    }
    curated = {
        'collections': {
            'variants_diseases': {
                'from_collections': ['variants'],
                'to_collections': ['ontology_terms'],
                'subtypes': [{
                    'discriminators': {'source': ['ClinGen']},
                }],
            },
            'variants_diseases_genes': {
                'from_collections': ['variants_diseases'],
                'to_collections': ['genes'],
                'subtypes': [{
                    'discriminators': {
                        'name': ['associated with'],
                        'method': ['ClinGen'],
                    },
                }],
            },
            'proteins_proteins': {
                'from_collections': ['proteins'],
                'to_collections': ['proteins'],
                'subtypes': [{
                    'discriminators': {'source': ['IntAct']},
                }],
            },
            'coding_variants_proteins_proteins': {
                'from_collections': ['coding_variants'],
                'to_collections': ['proteins_proteins'],
                'subtypes': [{
                    'discriminators': {
                        'name': ['modulates interaction of'],
                        'method': ['Arrayed semi-qY2H'],
                    },
                }],
            },
        },
    }

    result = build_schema_map(schema, curated)
    node_ids = {node['id'] for node in result['nodes']}

    assert 'variants_diseases' not in node_ids
    assert 'proteins_proteins' not in node_ids
    assert {edge['id'] for edge in result['edges']} == {
        'variants_diseases::variants::ontology_terms',
        'proteins_proteins::proteins::proteins',
    }
    by_collection = {link['collection']: link for link in result['edgeLinks']}
    disease = by_collection['variants_diseases_genes']
    assert disease['document'] == 'genes'
    assert disease['direction'] == 'to-document'
    assert disease['targetEdge'] == (
        'variants_diseases::variants::ontology_terms'
    )
    assert disease['label'] == 'ClinGen'
    assert disease['subtypes'][0]['name'] == ['associated with']
    variant = by_collection['coding_variants_proteins_proteins']
    assert variant['document'] == 'coding_variants'
    assert variant['direction'] == 'to-edge'
    assert variant['targetEdge'] == 'proteins_proteins::proteins::proteins'
    assert variant['label'] == 'Arrayed semi-qY2H'


def test_only_genes_mm_genes_is_shared_by_both_organism_views():
    schema = _graph_schema(
        [
            {
                'edge_collection': 'genes_mm_genes',
                'from_vertex_collections': ['genes'],
                'to_vertex_collections': ['mm_genes'],
            },
            {
                'edge_collection': 'genes_genes',
                'from_vertex_collections': ['genes'],
                'to_vertex_collections': ['genes'],
            },
            {
                'edge_collection': 'mm_genes_mm_genes',
                'from_vertex_collections': ['mm_genes'],
                'to_vertex_collections': ['mm_genes'],
            },
            {
                'edge_collection': 'transcripts_proteins',
                'from_vertex_collections': ['mm_transcripts'],
                'to_vertex_collections': ['proteins'],
            },
        ],
        [
            _document('genes'),
            _document('mm_genes'),
            _document('mm_transcripts'),
            _document('proteins'),
        ],
    )

    organisms = {
        edge['id']: edge['organism']
        for edge in build_schema_map(schema)['edges']
    }

    assert organisms == {
        'genes_mm_genes::genes::mm_genes': 'both',
        'genes_genes::genes::genes': 'human',
        'mm_genes_mm_genes::mm_genes::mm_genes': 'mouse',
        'transcripts_proteins::mm_transcripts::proteins': 'mouse',
    }


def test_mouse_collections_use_the_human_collection_style():
    schema = _graph_schema(
        [{
            'edge_collection': 'mm_genes_mm_genes',
            'from_vertex_collections': ['mm_genes'],
            'to_vertex_collections': ['mm_genes'],
        }],
        [_document('mm_genes')],
    )

    result = build_schema_map(schema)
    node = result['nodes'][0]

    assert node['label'] == 'mm_genes'
    assert node['shape'] == 'hexagon'
    assert node['color'] == '#8fceae'
    assert node['category'] == 'gene'


def test_blank_names_and_duplicate_documents_are_skipped():
    schema = _graph_schema(
        [
            {
                'from_vertex_collections': ['genes'],
                'to_vertex_collections': ['genes'],
            },
            {
                'edge_collection': 'genes_genes',
                'from_vertex_collections': ['genes', ''],
                'to_vertex_collections': ['genes'],
            },
            {
                'edge_collection': 'genes_genes',
                'from_vertex_collections': ['genes'],
                'to_vertex_collections': ['genes'],
            },
        ],
        [
            {'collection_type': 'document'},
            _document('genes', properties=[
                {'type': 'str'},
                {'name': 'note', 'type': ['null']},
            ]),
            _document('genes'),
            _document('motifs_QA'),
        ],
    )

    result = build_schema_map(schema)
    genes = next(node for node in result['nodes'] if node['id'] == 'genes')

    assert [edge['id'] for edge in result['edges']] == [
        'genes_genes::genes::genes',
    ]
    assert genes['properties'] == [{'name': 'note', 'type': 'str'}]
    assert 'motifs_QA' not in {node['id'] for node in result['nodes']}


def test_uncovered_edges_use_live_subtype_examples():
    schema = {
        'Graph Schema': [],
        'Collection Schema': [
            _document('transcripts'),
            _document('motifs'),
            {
                'collection_name': 'broken_examples',
                'collection_type': 'edge',
                'example_edge': {'_from': 'genes/ENSG00000129696'},
            },
            {
                'collection_name': 'transcripts_motifs',
                'collection_type': 'edge',
                'edge_properties': [
                    'not-a-property',
                    {'name': '_from', 'example': 'transcripts/ENST1'},
                    {'name': '_to', 'example': 'motifs/1'},
                ],
                'subtypes': [{
                    'properties': [
                        {'name': '_from', 'example': 'transcripts/ENST1'},
                        {'name': '_to', 'example': 'motifs/1'},
                    ],
                }],
            },
        ],
    }
    curated = {'collections': {'transcripts_motifs': {}}}

    result = build_schema_map(schema, curated)

    assert [edge['id'] for edge in result['edges']] == [
        'transcripts_motifs::transcripts::motifs',
    ]
    assert result['edges'][0]['subtypes'] == [{
        'name': [],
        'method': [],
        'source': [],
        'label': [],
    }]


def test_source_relation_without_source_uses_method():
    schema = _graph_schema(
        [{
            'edge_collection': 'proteins_proteins',
            'from_vertex_collections': ['proteins'],
            'to_vertex_collections': ['proteins'],
        }],
        [
            _document('proteins'),
            {
                'collection_name': 'proteins_proteins',
                'collection_type': 'edge',
                'edge_properties': [
                    {'name': 'method', 'enum': ['two hybrid']},
                ],
            },
        ],
    )

    result = build_schema_map(schema)

    assert result['edges'][0]['label'] == 'two hybrid'


def test_genes_genes_without_subtypes_reads_the_example():
    def label_for(edge_fields):
        schema = _graph_schema(
            [{
                'edge_collection': 'genes_genes',
                'from_vertex_collections': ['genes'],
                'to_vertex_collections': ['genes'],
            }],
            [
                _document('genes'),
                {
                    'collection_name': 'genes_genes',
                    'collection_type': 'edge',
                    'edge_properties': edge_fields.get('edge_properties', []),
                    'example_edge': edge_fields.get('example_edge'),
                },
            ],
        )
        return build_schema_map(schema)['edges'][0]['label']

    assert label_for({
        'edge_properties': [{
            'name': 'source',
            'enum': ['BioGRID', 'IGVF'],
        }],
    }) == 'BioGRID, IGVF'
    assert label_for({
        'example_edge': {
            'source': 'IGVF',
            'method': 'Perturb-seq',
        },
    }) == 'Perturb-seq'
    assert label_for({
        'example_edge': {'source': 'COXPRESdb'},
    }) == 'COXPRESdb'
    assert label_for({
        'example_edge': {'method': 1},
    }) == '1'


def test_canvas_label_keeps_three_names():
    schema = _graph_schema(
        [{
            'edge_collection': 'variants_genes',
            'from_vertex_collections': ['variants'],
            'to_vertex_collections': ['genes'],
        }],
        [
            _document('variants'),
            _document('genes'),
            {
                'collection_name': 'variants_genes',
                'collection_type': 'edge',
                'edge_properties': [{
                    'name': 'method',
                    'enum': ['eQTL', 'eQTL', 'GWAS', 'pQTL', 'sQTL'],
                }],
            },
        ],
    )

    result = build_schema_map(schema)

    assert result['edges'][0]['label'] == 'eQTL, GWAS, pQTL, ...'


def test_schema_page_renders(client):
    response = client.get('/schema')
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'Find a collection' in body
    assert 'href="/"' in body
    assert 'Human' in body
    assert 'Mouse' in body


def test_schema_map_route_without_graph(client):
    with patch('app.graph', None):
        response = client.get('/api/schema-map')
    assert response.status_code == 503
    assert response.get_json()['error'] == (
        'ArangoDB graph not initialized properly'
    )


def test_schema_map_route_returns_builder_result(client):
    schema = _graph_schema(
        [{
            'edge_collection': 'variants_genes',
            'from_vertex_collections': ['variants'],
            'to_vertex_collections': ['genes'],
        }],
        [_document('variants'), _document('genes')],
    )
    fake_graph = Mock()
    fake_graph.schema = schema
    with patch('app.graph', fake_graph), \
            patch('app.curated_edge_schema_for_map', None):
        response = client.get('/api/schema-map')

    assert response.status_code == 200
    payload = response.get_json()
    assert payload['edges'][0]['id'] == 'variants_genes::variants::genes'
    assert payload['nodes'][0]['id'] == 'variants'


def _variants_genes_graph():
    schema = _graph_schema(
        [{
            'edge_collection': 'variants_genes',
            'from_vertex_collections': ['variants'],
            'to_vertex_collections': ['genes'],
        }],
        [
            _document('variants'),
            _document('genes'),
            _edge('variants_genes'),
        ],
    )
    fake_graph = Mock()
    fake_graph.schema = schema
    return fake_graph


def test_schema_map_route_uses_startup_curated_schema(client):
    curated = {
        'collections': {
            'variants_genes': {
                'subtypes': [{
                    'discriminators': {'method': ['eQTL']},
                }],
            },
        },
    }
    with patch('app.graph', _variants_genes_graph()), \
            patch('app.curated_edge_schema_for_map', curated):
        response = client.get('/api/schema-map')

    assert response.status_code == 200
    assert response.get_json()['edges'][0]['label'] == 'eQTL'


def test_curated_edge_schema_is_loaded_from_file(tmp_path):
    curated_path = tmp_path / 'curated.json'
    curated_path.write_text(json.dumps({
        'collections': {'genes_genes': {}},
    }))
    with patch('app.CURATED_EDGE_SCHEMA_PATH', curated_path):
        loaded = _load_curated_edge_schema_for_map()

    assert loaded == {'collections': {'genes_genes': {}}}


def test_missing_curated_edge_schema_loads_as_empty(tmp_path):
    missing = tmp_path / 'missing.json'
    with patch('app.CURATED_EDGE_SCHEMA_PATH', missing):
        assert _load_curated_edge_schema_for_map() is None


def test_unreadable_curated_edge_schema_is_ignored(tmp_path, caplog):
    curated_path = tmp_path / 'curated.json'
    curated_path.write_text('{')
    with patch('app.CURATED_EDGE_SCHEMA_PATH', curated_path):
        loaded = _load_curated_edge_schema_for_map()

    assert loaded is None
    assert 'Failed to load curated edge schema' in caplog.text

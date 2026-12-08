"""Build a collection-level map of the catalog knowledge graph."""

from typing import Any, Dict, Iterable, List, Optional, Tuple

# Canvas label shows this many relationship names, then "...".
CANVAS_LABEL_LIMIT = 3
# These collections describe the link by data source, not by method.
# genes_genes is handled separately: BioGRID uses source, other
# sources use method, so the canvas label stays short.
_SOURCE_RELATION_COLLECTIONS = frozenset({
    'mm_genes_mm_genes',
    'proteins_proteins',
})
_BIOGRID_SOURCE = 'BioGRID'
# One canvas label. Source is the ontology file, not the relationship.
_FIXED_RELATION_LABELS = {
    'ontology_terms_ontology_terms': 'Ontology Relationship',
}
# Ortholog edges are the only relationship drawn on both organism views.
_BOTH_ORGANISM_COLLECTIONS = frozenset({'genes_mm_genes'})

# Colors and shapes follow the catalog overview figure.
# Each style is category, color, shape, width, height.
_GENE_ENTITY_STYLE = ('gene', '#8fceae', 'hexagon', 92, 84)
_VARIANT_ENTITY_STYLE = ('variant', '#f3c6c0', 'round-hexagon', 92, 84)
_PHENOTYPE_ENTITY_STYLE = ('phenotype', '#d5c6ea', 'pentagon', 90, 86)
_REGULATORY_ENTITY_STYLE = ('element', '#9ed6d4', 'round-rectangle', 124, 48)
_META_ENTITY_STYLE = ('other', '#c5ced6', 'ellipse', 92, 64)
_NODE_STYLES = {
    # Gene-centric entities.
    'genes': _GENE_ENTITY_STYLE,
    'transcripts': _GENE_ENTITY_STYLE,
    'proteins': _GENE_ENTITY_STYLE,
    'pathways': _GENE_ENTITY_STYLE,
    'motifs': _GENE_ENTITY_STYLE,
    'genes_structure': _GENE_ENTITY_STYLE,
    'complexes': _GENE_ENTITY_STYLE,
    # Variant-centric entities.
    'variants': _VARIANT_ENTITY_STYLE,
    'coding_variants': _VARIANT_ENTITY_STYLE,
    # Annotation entities.
    # Diseases and biosamples live in ontology_terms.
    'drugs': _PHENOTYPE_ENTITY_STYLE,
    'ontology_terms': _PHENOTYPE_ENTITY_STYLE,
    # Genomic elements.
    'genomic_elements': _REGULATORY_ENTITY_STYLE,
    # Meta entities.
    'gene_programs': _META_ENTITY_STYLE,
}
_DEFAULT_NODE_STYLE = _META_ENTITY_STYLE

EdgeEndpoints = Tuple[str, str, str]


def build_schema_map(
    graph_schema: Dict[str, Any],
    curated_edge_schema: Optional[Dict[str, Any]] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Return nodes (document collections) and links (edge collections).

    Links come from Arango graph edge definitions. Edge collections that
    those definitions do not cover take their endpoints from ``_from`` /
    ``_to`` examples on simple edges and on the curated edge file (the merged
    schema drops those examples). A curated collection that is missing or
    empty is not in the live schema, so it is not drawn. An edge that
    connects a document to another edge collection links onto that
    existing edge instead of adding a node. Document collections with no
    link are omitted.
    """
    graph_schema = graph_schema or {}
    collection_schema = graph_schema.get('Collection Schema') or []
    live_names = {
        entry.get('collection_name')
        for entry in collection_schema
        if entry.get('collection_name')
    }
    curated_collections = {}
    curated_absent = set()
    if curated_edge_schema:
        defined = curated_edge_schema.get('collections') or {}
        curated_absent = set(defined) - live_names
        curated_collections = {
            name: entry
            for name, entry in defined.items()
            if name in live_names
        }

    nodes_by_id = {}
    for entry in collection_schema:
        if entry.get('collection_type') != 'document':
            continue
        name = entry.get('collection_name')
        if not name or _is_qa_collection(name) or name in nodes_by_id:
            continue
        nodes_by_id[name] = _document_node(entry)

    endpoints = _curated_collection_endpoints(curated_collections)
    curated_names = {
        collection_name
        for collection_name, _source, _target in endpoints
    }
    for collection_name, source, target in _edge_definition_endpoints(
        graph_schema
    ):
        if (
            collection_name in curated_names
            or collection_name in curated_absent
        ):
            continue
        endpoints.append((collection_name, source, target))
    covered = {
        collection_name
        for collection_name, _source, _target in endpoints
    }
    endpoints.extend(_example_endpoints(
        collection_schema,
        curated_collections,
        skip_collections=covered,
    ))

    edges = []
    edge_names = _edge_collection_names(collection_schema)
    regular_endpoints = []
    qualifier_endpoints = []
    for collection_name, source, target in endpoints:
        source_is_edge = source in edge_names
        target_is_edge = target in edge_names
        if source_is_edge != target_is_edge:
            qualifier_endpoints.append((collection_name, source, target))
            continue
        regular_endpoints.append((collection_name, source, target))

    edges_by_collection = {}
    for collection_name, source, target in regular_endpoints:
        _ensure_node(nodes_by_id, source)
        _ensure_node(nodes_by_id, target)
        edge = _edge_payload(
            collection_name,
            source,
            target,
            _find_collection(collection_schema, collection_name),
            curated_collections.get(collection_name),
        )
        edges.append(edge)
        edges_by_collection.setdefault(collection_name, []).append(edge)

    edge_links = []
    for collection_name, source, target in qualifier_endpoints:
        host_name = source if source in edge_names else target
        document = target if source in edge_names else source
        _ensure_node(nodes_by_id, document)
        entry = _find_collection(collection_schema, collection_name)
        curated_collection = curated_collections.get(collection_name)
        for host in edges_by_collection.get(host_name, []):
            if not _qualifier_matches_host(document, host):
                continue
            edge_links.append(_edge_link_payload(
                collection_name,
                document,
                host,
                source in edge_names,
                entry,
                curated_collection,
            ))

    linked = {edge['source'] for edge in edges}
    linked.update(edge['target'] for edge in edges)
    linked.update(link['document'] for link in edge_links)
    nodes = [
        node for node in nodes_by_id.values()
        if node['id'] in linked
    ]
    return {
        'nodes': nodes,
        'edges': edges,
        'edgeLinks': edge_links,
    }


def _document_node(entry: Dict[str, Any]) -> Dict[str, Any]:
    name = entry['collection_name']
    node = _node_shell(name)
    properties = []
    for prop in entry.get('document_properties') or []:
        prop_name = prop.get('name')
        if not prop_name:
            continue
        properties.append({
            'name': prop_name,
            'type': _property_type(prop),
        })
    node['properties'] = properties
    return node


def _node_shell(name: str) -> Dict[str, Any]:
    category, color, shape, width, height = _style_for(name)
    return {
        'id': name,
        'label': name,
        'category': category,
        'color': color,
        'shape': shape,
        'width': width,
        'height': height,
        'properties': [],
    }


def _style_for(name: str) -> Tuple[str, str, str, int, int]:
    if name in _NODE_STYLES:
        return _NODE_STYLES[name]
    # Mouse collections use the same shape and color as the human one.
    if name.startswith('mm_') and name[3:] in _NODE_STYLES:
        return _NODE_STYLES[name[3:]]
    return _DEFAULT_NODE_STYLE


def _ensure_node(nodes_by_id: Dict[str, Dict[str, Any]], name: str) -> None:
    if name and name not in nodes_by_id:
        nodes_by_id[name] = _node_shell(name)


def _edge_definition_endpoints(
    graph_schema: Dict[str, Any],
) -> List[EdgeEndpoints]:
    endpoints: List[EdgeEndpoints] = []
    seen = set()
    for graph in graph_schema.get('Graph Schema') or []:
        for definition in graph.get('edge_definitions') or []:
            collection_name = definition.get('edge_collection')
            if not collection_name:
                continue
            sources = definition.get('from_vertex_collections') or []
            targets = definition.get('to_vertex_collections') or []
            for source in sources:
                for target in targets:
                    _add_endpoint(
                        endpoints, seen, collection_name, source, target
                    )
    return endpoints


def _curated_collection_endpoints(
    curated_collections: Dict[str, Any],
) -> List[EdgeEndpoints]:
    """One link per declared from/to collection pair.

    A human/mouse split on both sides pairs within an organism. Other
    lists use every combination.
    """
    endpoints: List[EdgeEndpoints] = []
    seen = set()
    for collection_name, curated_collection in curated_collections.items():
        sources = curated_collection.get('from_collections') or []
        targets = curated_collection.get('to_collections') or []
        for source, target in _endpoint_pairs(sources, targets):
            _add_endpoint(
                endpoints, seen, collection_name, source, target
            )
    return endpoints


def _endpoint_pairs(
    sources: List[str],
    targets: List[str],
) -> List[Tuple[str, str]]:
    """Pair human with human and mouse with mouse when both sides split."""
    if len(sources) > 1 and len(targets) > 1:
        human_sources = [name for name in sources if not _is_mouse(name)]
        mouse_sources = [name for name in sources if _is_mouse(name)]
        human_targets = [name for name in targets if not _is_mouse(name)]
        mouse_targets = [name for name in targets if _is_mouse(name)]
        if (
            human_sources and mouse_sources
            and human_targets and mouse_targets
        ):
            return (
                [(source, target) for source in human_sources
                 for target in human_targets]
                + [(source, target) for source in mouse_sources
                   for target in mouse_targets]
            )
    return [
        (source, target)
        for source in sources
        for target in targets
    ]


def _is_mouse(collection_name: str) -> bool:
    return collection_name.startswith('mm_')


def _is_qa_collection(name: Optional[str]) -> bool:
    return bool(name) and name.endswith('QA')


def _example_endpoints(
    collection_schema: List[Dict[str, Any]],
    curated_collections: Dict[str, Any],
    skip_collections: Optional[Iterable[str]] = None,
) -> List[EdgeEndpoints]:
    skipped = set(skip_collections or ())
    endpoints: List[EdgeEndpoints] = []
    seen = set()
    for entry in collection_schema:
        if entry.get('collection_type') != 'edge':
            continue
        collection_name = entry.get('collection_name')
        if collection_name in skipped:
            continue
        for source, target in _endpoints_from_example_edge(
            entry.get('example_edge')
        ):
            _add_endpoint(endpoints, seen, collection_name, source, target)
        for source, target in _endpoints_from_properties(
            entry.get('edge_properties')
        ):
            _add_endpoint(endpoints, seen, collection_name, source, target)
        for subtype in entry.get('subtypes') or []:
            for source, target in _endpoints_from_properties(
                subtype.get('properties')
            ):
                _add_endpoint(
                    endpoints, seen, collection_name, source, target
                )
    for collection_name, curated_collection in curated_collections.items():
        if collection_name in skipped:
            continue
        for subtype in curated_collection.get('subtypes') or []:
            for source, target in _endpoints_from_properties(
                subtype.get('properties')
            ):
                _add_endpoint(
                    endpoints, seen, collection_name, source, target
                )
    return endpoints


def _add_endpoint(
    endpoints: List[EdgeEndpoints],
    seen: set,
    collection_name: Optional[str],
    source: Optional[str],
    target: Optional[str],
) -> None:
    if not collection_name or not source or not target:
        return
    if (
        _is_qa_collection(collection_name)
        or _is_qa_collection(source)
        or _is_qa_collection(target)
    ):
        return
    key = (collection_name, source, target)
    if key in seen:
        return
    seen.add(key)
    endpoints.append(key)


def _endpoints_from_example_edge(example: Any) -> List[Tuple[str, str]]:
    if not isinstance(example, dict):
        return []
    source = _collection_from_handle(example.get('_from'))
    target = _collection_from_handle(example.get('_to'))
    if source and target:
        return [(source, target)]
    return []


def _endpoints_from_properties(
    properties: Optional[Iterable[Dict[str, Any]]],
) -> List[Tuple[str, str]]:
    source = None
    target = None
    for prop in properties or []:
        if not isinstance(prop, dict):
            continue
        if prop.get('name') == '_from':
            source = _collection_from_handle(prop.get('example')) or source
        elif prop.get('name') == '_to':
            target = _collection_from_handle(prop.get('example')) or target
    if source and target:
        return [(source, target)]
    return []


def _collection_from_handle(value: Any) -> Optional[str]:
    if not isinstance(value, str) or '/' not in value:
        return None
    name = value.split('/', 1)[0].strip()
    return name or None


def _edge_collection_names(
    collection_schema: List[Dict[str, Any]],
) -> set:
    return {
        entry.get('collection_name')
        for entry in collection_schema
        if (
            entry.get('collection_type') == 'edge'
            and entry.get('collection_name')
        )
    }


def _edge_link_payload(
    collection_name: str,
    document: str,
    host: Dict[str, Any],
    toward_document: bool,
    entry: Optional[Dict[str, Any]],
    curated_collection: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """A document's link onto an existing edge, not a new collection node."""
    subtypes = _subtypes_for(entry, curated_collection)
    edge_properties = (entry or {}).get('edge_properties') or []
    names = _display_names(
        subtypes,
        edge_properties,
        collection_name,
        (entry or {}).get('example_edge'),
    )
    return {
        'id': '{}::{}::{}'.format(
            collection_name, host['id'], document,
        ),
        'collection': collection_name,
        'document': document,
        'targetEdge': host['id'],
        'direction': 'to-document' if toward_document else 'to-edge',
        'label': _canvas_label(names),
        'organism': _document_organism(document),
        'subtypes': [
            _summarize_subtype(subtype, collection_name)
            for subtype in subtypes
        ],
    }


def _edge_payload(
    collection_name: str,
    source: str,
    target: str,
    entry: Optional[Dict[str, Any]],
    curated_collection: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    subtypes = _subtypes_for(entry, curated_collection)
    edge_properties = (entry or {}).get('edge_properties') or []
    names = _display_names(
        subtypes,
        edge_properties,
        collection_name,
        (entry or {}).get('example_edge'),
    )
    return {
        'id': '{}::{}::{}'.format(collection_name, source, target),
        'source': source,
        'target': target,
        'collection': collection_name,
        'label': _canvas_label(names),
        'organism': _edge_organism(collection_name, source, target),
        'subtypes': [
            _summarize_subtype(subtype, collection_name)
            for subtype in subtypes
        ],
    }


def _edge_organism(collection_name: str, source: str, target: str) -> str:
    """Human, mouse, or both. genes_mm_genes is the only shared edge."""
    if collection_name in _BOTH_ORGANISM_COLLECTIONS:
        return 'both'
    if source.startswith('mm_') or target.startswith('mm_'):
        return 'mouse'
    return 'human'


def _document_organism(collection_name: str) -> str:
    """A collection is mouse when its name starts with mm_."""
    if _is_mouse(collection_name):
        return 'mouse'
    return 'human'


def _qualifier_matches_host(
    document: str,
    host: Dict[str, Any],
) -> bool:
    """A qualifier attaches only to host edges of its own organism.

    genes_transcripts is drawn for human and for mouse. A qualifier such
    as genes_transcripts_genomic_elements names genomic_elements, which
    is human, so it attaches to the human host edge only.
    """
    host_organism = host['organism']
    if host_organism == 'both':
        return True
    return host_organism == _document_organism(document)


def _subtypes_for(
    entry: Optional[Dict[str, Any]],
    curated_collection: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if curated_collection and curated_collection.get('subtypes'):
        return curated_collection['subtypes']
    if entry and entry.get('subtypes'):
        return entry['subtypes']
    return []


def _display_names(
    subtypes: List[Dict[str, Any]],
    edge_properties: List[Dict[str, Any]],
    collection_name: str,
    example_edge: Any = None,
) -> List[str]:
    """Relationship text between the edge's from and to collections.

    Use method values when the collection has any. Otherwise use source
    values. mm_genes_mm_genes and proteins_proteins always use source.
    genes_genes uses source for BioGRID and method for every other
    source. ontology_terms_ontology_terms uses one fixed label.
    """
    fixed = _FIXED_RELATION_LABELS.get(collection_name)
    if fixed:
        return [fixed]
    if collection_name == 'genes_genes':
        return _genes_genes_names(
            subtypes, edge_properties, example_edge
        )
    methods = _relation_field_values(
        subtypes, edge_properties, example_edge, 'method'
    )
    sources = _relation_field_values(
        subtypes, edge_properties, example_edge, 'source'
    )
    if (
        collection_name not in _SOURCE_RELATION_COLLECTIONS
        and methods
    ):
        return methods
    if sources:
        return sources
    if methods:
        return methods
    return [collection_name]


def _genes_genes_names(
    subtypes: List[Dict[str, Any]],
    edge_properties: List[Dict[str, Any]],
    example_edge: Any,
) -> List[str]:
    """BioGRID stays the source name. Every other source uses method."""
    if subtypes:
        names = []
        for subtype in subtypes:
            names.extend(_genes_genes_subtype_names(subtype))
        unique = _unique(names)
        if unique:
            return unique
    sources = _relation_field_values(
        [], edge_properties, example_edge, 'source'
    )
    if _BIOGRID_SOURCE in sources:
        return _unique([_BIOGRID_SOURCE] + [
            item for item in sources if item != _BIOGRID_SOURCE
        ])
    methods = _relation_field_values(
        [], edge_properties, example_edge, 'method'
    )
    if methods:
        return methods
    if sources:
        return sources
    return ['genes_genes']


def _genes_genes_subtype_names(subtype: Dict[str, Any]) -> List[str]:
    sources = _values_for(subtype, 'source')
    if _BIOGRID_SOURCE in sources:
        return [_BIOGRID_SOURCE] + [
            item for item in sources if item != _BIOGRID_SOURCE
        ]
    methods = _values_for(subtype, 'method')
    return methods or sources


def _relation_field_values(
    subtypes: List[Dict[str, Any]],
    edge_properties: List[Dict[str, Any]],
    example_edge: Any,
    key: str,
) -> List[str]:
    values = _unique(_values_across(subtypes, key))
    if values:
        return values
    values = _unique(_enum_values(edge_properties, key))
    if values:
        return values
    return _example_field_values(example_edge, key)


def _example_field_values(example: Any, key: str) -> List[str]:
    if not isinstance(example, dict):
        return []
    return _as_str_list(example.get(key))


def _values_across(
    subtypes: List[Dict[str, Any]],
    key: str,
) -> List[str]:
    values = []
    for subtype in subtypes:
        values.extend(_values_for(subtype, key))
    return values


def _values_for(subtype: Dict[str, Any], key: str) -> List[str]:
    discriminators = subtype.get('discriminators') or {}
    if discriminators.get(key):
        return _as_str_list(discriminators[key])
    return _enum_values(subtype.get('properties'), key)


def _enum_values(
    properties: Optional[Iterable[Dict[str, Any]]],
    key: str,
) -> List[str]:
    for prop in properties or []:
        if not isinstance(prop, dict) or prop.get('name') != key:
            continue
        if prop.get('enum'):
            return _as_str_list(prop['enum'])
    return []


def _summarize_subtype(
    subtype: Dict[str, Any],
    collection_name: str,
) -> Dict[str, List[str]]:
    source = _values_for(subtype, 'source')
    method = _values_for(subtype, 'method')
    label = _values_for(subtype, 'label')
    if _hide_subtype_method(collection_name, source):
        method = []
    if collection_name == 'proteins_proteins':
        label = []
    return {
        'name': _values_for(subtype, 'name'),
        'method': method,
        'source': source,
        'label': label,
    }


def _hide_subtype_method(collection_name: str, sources: List[str]) -> bool:
    """Drop long method lists that are not the canvas label."""
    if collection_name in _SOURCE_RELATION_COLLECTIONS:
        return True
    return (
        collection_name == 'genes_genes'
        and _BIOGRID_SOURCE in sources
    )


def _canvas_label(names: List[str]) -> str:
    if len(names) <= CANVAS_LABEL_LIMIT:
        return ', '.join(names)
    shown = ', '.join(names[:CANVAS_LABEL_LIMIT])
    return '{}, ...'.format(shown)


def _find_collection(
    collection_schema: List[Dict[str, Any]],
    name: str,
) -> Optional[Dict[str, Any]]:
    for entry in collection_schema:
        if entry.get('collection_name') == name:
            return entry
    return None


def _property_type(prop: Dict[str, Any]) -> str:
    type_value = prop.get('type')
    if isinstance(type_value, list):
        non_null = [str(item) for item in type_value if item != 'null']
        return non_null[0] if non_null else 'str'
    if type_value is None or type_value == 'NoneType':
        return 'null'
    return str(type_value)


def _as_str_list(value: Any) -> List[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [
            str(item) for item in value
            if item is not None and str(item) != ''
        ]
    if value is None:
        return []
    return [str(value)]


def _unique(items: Iterable[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result

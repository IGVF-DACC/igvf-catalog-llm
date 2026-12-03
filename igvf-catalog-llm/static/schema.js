(function () {
  const schemaError = document.getElementById('schema-error');
  if (typeof cytoscape !== 'function') {
    schemaError.hidden = false;
    schemaError.textContent = 'The graph library failed to load.';
    return;
  }
  const schemaEmpty = document.getElementById('schema-empty');
  const schemaToolbar = document.getElementById('schema-toolbar');
  const schemaBody = document.getElementById('schema-body');
  const schemaHint = document.getElementById('schema-hint');
  const schemaHover = document.getElementById('schema-hover');
  const schemaSearch = document.getElementById('schema-search');
  const schemaDetail = document.getElementById('schema-detail');
  const viewHuman = document.getElementById('view-human');
  const viewMouse = document.getElementById('view-mouse');

  let graph = null;
  let schemaPayload = null;
  let organismView = 'human';

  const HUMAN_POSITIONS = {
    proteins: { x: 768, y: 101 },
    variants: { x: 280, y: 142 },
    motifs: { x: 933, y: 185 },
    complexes: { x: 525, y: 195 },
    drugs: { x: 113, y: 246 },
    genes_structure: { x: 828, y: 267 },
    transcripts: { x: 616, y: 319 },
    variants_drugs: { x: 889, y: 351 },
    coding_variants: { x: 109, y: 441 },
    mm_genes: { x: 940, y: 449 },
    genes: { x: 694, y: 465 },
    pathways: { x: 900, y: 614 },
    ontology_terms: { x: 271, y: 643 },
    proteins_proteins: { x: 108, y: 670 },
    variants_diseases: { x: 841, y: 717 },
    gene_programs: { x: 723, y: 741 },
    genomic_elements: { x: 454, y: 757 },
    genes_transcripts: { x: 627, y: 792 },
  };

  const MOUSE_POSITIONS = {
    mm_genes: { x: 342, y: 117 },
    genes: { x: 649, y: 113 },
    proteins: { x: 919, y: 213 },
    mm_genomic_elements: { x: 138, y: 313 },
    mm_transcripts: { x: 579, y: 363 },
    mm_variants: { x: 477, y: 574 },
    ontology_terms: { x: 240, y: 582 },
    mm_genes_structure: { x: 763, y: 582 },
  };

  function placeMouse(cy) {
    const extras = [];
    cy.nodes().forEach(function (node) {
      const position = MOUSE_POSITIONS[node.id()];
      if (position) {
        node.position(position);
        return;
      }
      extras.push(node);
    });
    extras.forEach(function (node, index) {
      node.position({ x: index * 200, y: 520 });
    });
  }

  function fitAll() {
    if (!graph) {
      return;
    }
    if (organismView === 'mouse') {
      fitWithLabels(graph, 16);
    } else {
      graph.fit(graph.elements(), 28);
    }
  }

  function fitWithLabels(cy, padding) {
    const box = cy.elements().boundingBox({ includeLabels: true });
    const availableWidth = cy.width() - padding * 2;
    const availableHeight = cy.height() - padding * 2;
    const zoom = Math.min(availableWidth / box.w, availableHeight / box.h);
    cy.zoom(zoom);
    cy.pan({
      x: (cy.width() - box.w * zoom) / 2 - box.x1 * zoom,
      y: (cy.height() - box.h * zoom) / 2 - box.y1 * zoom,
    });
  }

  function placeHuman(cy) {
    const extras = [];
    cy.nodes().forEach(function (node) {
      const position = HUMAN_POSITIONS[node.id()];
      if (position) {
        node.position(position);
        return;
      }
      extras.push(node);
    });
    extras.forEach(function (node, index) {
      node.position({ x: 1100, y: index * 120 });
    });
  }

  function packComponents(cy) {
    const components = cy.elements().components();
    if (components.length < 2) {
      return;
    }
    const gap = 80;
    const boxes = components.map(function (comp) {
      const bb = comp.boundingBox({ includeLabels: false });
      return {
        comp: comp,
        w: Math.max(bb.w, 1),
        h: Math.max(bb.h, 1),
      };
    });
    boxes.sort(function (a, b) {
      return (b.w * b.h) - (a.w * a.h);
    });
    const widest = boxes.reduce(function (max, box) {
      return Math.max(max, box.w);
    }, 0);
    const totalArea = boxes.reduce(function (sum, box) {
      return sum + box.w * box.h;
    }, 0);
    const targetWidth = Math.max(widest, Math.sqrt(totalArea) * 1.2);
    let x = 0;
    let y = 0;
    let rowHeight = 0;
    boxes.forEach(function (box) {
      if (x > 0 && x + box.w > targetWidth) {
        x = 0;
        y += rowHeight + gap;
        rowHeight = 0;
      }
      const bb = box.comp.boundingBox({ includeLabels: false });
      box.comp.shift({ x: x - bb.x1, y: y - bb.y1 });
      x += box.w + gap;
      rowHeight = Math.max(rowHeight, box.h);
    });
  }

  function showError(message) {
    if (!message) {
      schemaError.hidden = true;
      schemaError.textContent = '';
      return;
    }
    schemaError.hidden = false;
    schemaError.textContent = message;
  }

  function showPlaceholder() {
    schemaDetail.replaceChildren();
    const note = document.createElement('p');
    note.className = 'empty';
    note.textContent = 'Select a collection or relationship.';
    schemaDetail.appendChild(note);
  }

  function addHeading(text) {
    const heading = document.createElement('h3');
    heading.textContent = text;
    schemaDetail.appendChild(heading);
  }

  function addMeta(text) {
    const meta = document.createElement('p');
    meta.className = 'status';
    meta.textContent = text;
    schemaDetail.appendChild(meta);
  }

  function addSection(title, lines) {
    const heading = document.createElement('h4');
    heading.textContent = title;
    schemaDetail.appendChild(heading);
    if (!lines.length) {
      const note = document.createElement('p');
      note.className = 'empty';
      note.textContent = 'None';
      schemaDetail.appendChild(note);
      return;
    }
    const list = document.createElement('ul');
    lines.forEach(function (line) {
      const item = document.createElement('li');
      item.textContent = line;
      list.appendChild(item);
    });
    schemaDetail.appendChild(list);
  }

  function subtypeLines(subtype) {
    return ['name', 'method', 'source', 'label'].reduce(function (lines, key) {
      const values = subtype[key] || [];
      if (values.length) {
        lines.push(key + ': ' + values.join(', '));
      }
      return lines;
    }, []);
  }

  function relationshipPhrase(edge) {
    const from = edge.source().data('label');
    const to = edge.target().data('label');
    const relation = edge.data('label');
    if (relation) {
      return from + ' — ' + relation + ' → ' + to;
    }
    return from + ' → ' + to;
  }

  function showNodeDetail(node) {
    const data = node.data();
    schemaDetail.replaceChildren();
    addHeading(data.label);
    addMeta(data.id);
    addSection('Fields', (data.properties || []).map(function (prop) {
      return prop.name + ' · ' + (prop.type || 'str');
    }));
    const edges = node.connectedEdges();
    const pairCount = {};
    edges.forEach(function (edge) {
      const key = edge.source().id() + '\0' + edge.target().id();
      pairCount[key] = (pairCount[key] || 0) + 1;
    });
    const lines = edges.map(function (edge) {
      const key = edge.source().id() + '\0' + edge.target().id();
      let line = relationshipPhrase(edge);
      if (pairCount[key] > 1) {
        line += ' (' + edge.data('collection') + ')';
      }
      return line;
    });
    lines.sort(function (a, b) {
      return a.localeCompare(b, undefined, { sensitivity: 'base' });
    });
    addSection('Relationships', lines);
  }

  function showEdgeDetail(edge) {
    const data = edge.data();
    schemaDetail.replaceChildren();
    addHeading(relationshipPhrase(edge));
    addMeta(data.collection);
    const subtypes = data.subtypes || [];
    if (!subtypes.length) {
      addSection('Subtypes', []);
      return;
    }
    subtypes.forEach(function (subtype, index) {
      addSection('Subtype ' + (index + 1), subtypeLines(subtype));
    });
  }

  function clearFocus() {
    if (!graph) {
      return;
    }
    applySearch(schemaSearch.value, false);
  }

  function focusElements(elements, primary) {
    graph.elements().removeClass('dim lit');
    graph.elements().difference(elements).addClass('dim');
    primary.addClass('lit');
  }

  function separateParallelEdges(cy) {
    const groups = {};
    cy.edges().forEach(function (edge) {
      if (edge.source().id() === edge.target().id()) {
        return;
      }
      const key = [edge.source().id(), edge.target().id()].sort().join('\0');
      if (!groups[key]) {
        groups[key] = [];
      }
      groups[key].push(edge);
    });
    Object.keys(groups).forEach(function (key) {
      const group = groups[key];
      if (group.length < 2) {
        return;
      }
      const mid = (group.length - 1) / 2;
      const anchor = key.split('\0')[0];
      group.forEach(function (edge, index) {
        let distance = (index - mid) * 70;
        if (edge.source().id() !== anchor) {
          distance = -distance;
        }
        edge.data('curveDistance', distance);
      });
    });
  }

  function edgesForView(edges, view) {
    return edges.filter(function (edge) {
      return edge.organism === 'both' || edge.organism === view;
    });
  }

  function collectionLabel(name, view) {
    if (view === 'mouse' && name === 'proteins') {
      return 'Mouse Proteins';
    }
    return String(name || '').split('_').filter(function (word) {
      return word;
    }).map(function (word) {
      if (word === 'mm') {
        word = 'mouse';
      }
      return word.charAt(0).toUpperCase() + word.slice(1);
    }).join(' ');
  }

  function renderSchema(payload) {
    const visibleEdges = edgesForView(payload.edges || [], organismView);
    const linked = {};
    visibleEdges.forEach(function (edge) {
      linked[edge.source] = true;
      linked[edge.target] = true;
    });
    const nodes = (payload.nodes || []).filter(function (node) {
      return linked[node.id];
    }).map(function (node) {
      return Object.assign({}, node, {
        label: collectionLabel(node.id, organismView),
      });
    });
    if (graph) {
      graph.destroy();
      graph = null;
    }
    if (!nodes.length) {
      schemaEmpty.hidden = false;
      schemaEmpty.textContent = 'No collections in this view.';
      schemaBody.hidden = true;
      schemaHint.hidden = true;
      return;
    }
    schemaEmpty.hidden = true;
    schemaToolbar.hidden = false;
    schemaBody.hidden = false;
    schemaHint.hidden = false;
    showPlaceholder();

    graph = cytoscape({
      container: document.getElementById('schema-graph'),
      elements: nodes.map(function (node) {
        return { data: node };
      }).concat(visibleEdges.map(function (edge) {
        return {
          data: Object.assign({}, edge),
        };
      })),
      minZoom: 0.05,
      maxZoom: 4,
      wheelSensitivity: 0.25,
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            'font-size': 11,
            'background-color': 'data(color)',
            shape: 'data(shape)',
            width: 'data(width)',
            height: 'data(height)',
            color: '#1c2430',
            'text-outline-width': 2,
            'text-outline-color': '#fafcfd',
            'text-wrap': 'wrap',
            'text-max-width': function (node) {
              return Math.max(node.data('width') - 10, 36);
            },
            'text-valign': 'center',
            'text-halign': 'center',
          },
        },
        {
          selector: 'node.lit',
          style: {
            'border-width': 3,
            'border-color': '#0b6e99',
          },
        },
        {
          selector: 'edge',
          style: {
            width: 1.5,
            'line-color': '#8aa0ad',
            'target-arrow-color': '#8aa0ad',
            'target-arrow-shape': 'triangle',
            'curve-style': 'unbundled-bezier',
            'control-point-distances': 'data(curveDistance)',
            'control-point-weights': 0.5,
            'arrow-scale': 0.8,
            'loop-direction': '-50deg',
            'loop-sweep': '-80deg',
            label: 'data(label)',
            'font-size': 10,
            color: '#1c2430',
            'text-rotation': 'autorotate',
            'text-wrap': 'wrap',
            'text-max-width': 120,
            'text-background-color': '#ffffff',
            'text-background-opacity': 1,
            'text-background-padding': '3px',
            'text-background-shape': 'roundrectangle',
            'text-border-width': 1,
            'text-border-color': '#c5ced6',
            'text-border-opacity': 1,
          },
        },
        {
          selector: 'edge.lit',
          style: {
            width: 2.5,
            'line-color': '#0b6e99',
            'target-arrow-color': '#0b6e99',
            'text-border-color': '#0b6e99',
          },
        },
        {
          selector: '.dim',
          style: {
            opacity: 0.15,
          },
        },
      ],
      layout: {
        name: 'preset',
      },
    });

    separateParallelEdges(graph);
    if (organismView === 'mouse') {
      placeMouse(graph);
      graph.style()
        .selector('edge')
        .style({
          'font-size': 14,
          'text-max-width': 130,
        })
        .update();
      graph.edges().forEach(function (edge) {
        if (edge.data('curveDistance') == null) {
          edge.data('curveDistance', 0);
        }
        if (edge.source().id() === edge.target().id()) {
          edge.style({
            'loop-direction': '-90deg',
            'loop-sweep': '55deg',
            'control-point-step-size': 48,
            'text-rotation': '0deg',
            'text-margin-y': -10,
            'font-size': 13,
          });
        }
      });
    } else {
      graph.edges().forEach(function (edge, index) {
        if (edge.data('curveDistance') != null || edge.source().id() === edge.target().id()) {
          return;
        }
        edge.data('curveDistance', index % 2 === 0 ? 40 : -40);
      });
      placeHuman(graph);
    }
    fitAll();

    graph.on('tap', function (event) {
      if (event.target === graph) {
        clearFocus();
      }
    });
    graph.on('tap', 'node', function (event) {
      const node = event.target;
      focusElements(node.closedNeighborhood(), node);
      showNodeDetail(node);
    });
    graph.on('tap', 'edge', function (event) {
      const edge = event.target;
      focusElements(edge.union(edge.connectedNodes()), edge);
      showEdgeDetail(edge);
    });
    graph.on('mouseover', 'node, edge', function (event) {
      const data = event.target.data();
      if (!schemaHover) {
        return;
      }
      if (data.source) {
        schemaHover.textContent = relationshipPhrase(event.target);
      } else {
        schemaHover.textContent = data.id;
      }
    });
    graph.on('mouseout', 'node, edge', function () {
      if (schemaHover) {
        schemaHover.textContent = searchSummary(schemaSearch.value);
      }
    });
    applySearch(schemaSearch.value);
  }

  function setOrganismView(view) {
    organismView = view;
    viewHuman.classList.toggle('active', view === 'human');
    viewMouse.classList.toggle('active', view === 'mouse');
    if (schemaPayload) {
      renderSchema(schemaPayload);
    }
  }

  function matchingNodes(rawQuery) {
    const query = (rawQuery || '').trim().toLowerCase();
    if (!graph || !query) {
      return null;
    }
    return graph.nodes().filter(function (node) {
      const data = node.data();
      return (data.label || '').toLowerCase().indexOf(query) !== -1 ||
        (data.id || '').toLowerCase().indexOf(query) !== -1;
    });
  }

  function searchSummary(rawQuery) {
    const matches = matchingNodes(rawQuery);
    if (!matches) {
      return '';
    }
    if (!matches.length) {
      return 'No matching collection.';
    }
    return matches.length + ' collection' + (matches.length === 1 ? '' : 's');
  }

  function applySearch(rawQuery, fit) {
    if (!graph) {
      return;
    }
    const matches = matchingNodes(rawQuery);
    graph.elements().removeClass('dim lit');
    showPlaceholder();
    if (!matches) {
      if (fit !== false) {
        fitAll();
      }
      if (schemaHover) {
        schemaHover.textContent = '';
      }
      return;
    }
    if (!matches.length) {
      graph.elements().addClass('dim');
      if (schemaHover) {
        schemaHover.textContent = searchSummary(rawQuery);
      }
      return;
    }
    const neighborhood = matches.closedNeighborhood();
    graph.elements().difference(neighborhood).addClass('dim');
    if (fit !== false) {
      graph.fit(neighborhood, 48);
    }
    if (schemaHover) {
      schemaHover.textContent = searchSummary(rawQuery);
    }
  }

  async function loadSchema() {
    try {
      const response = await fetch('/api/schema-map');
      const data = await response.json().catch(function () {
        return { error: 'Request failed with status ' + response.status };
      });
      if (!response.ok) {
        showError(data.error || 'Request failed with status ' + response.status);
        schemaEmpty.hidden = false;
        schemaEmpty.textContent = 'Schema map is unavailable.';
        return;
      }
      schemaPayload = data;
      schemaToolbar.hidden = false;
      renderSchema(data);
    } catch (err) {
      showError(err.message || 'Could not load the schema map.');
      schemaEmpty.hidden = false;
      schemaEmpty.textContent = 'Schema map is unavailable.';
    }
  }

  schemaSearch.addEventListener('input', function () {
    applySearch(schemaSearch.value);
  });
  viewHuman.addEventListener('click', function () {
    setOrganismView('human');
  });
  viewMouse.addEventListener('click', function () {
    setOrganismView('mouse');
  });

  loadSchema();
})();

(function () {
  // Closest the canvas can zoom out.
  const MIN_ZOOM = 0.05;
  // Closest the canvas can zoom in.
  const MAX_ZOOM = 4;
  // How fast one scroll-wheel notch changes the zoom.
  const WHEEL_SENSITIVITY = 0.25;
  // Empty margin, in pixels, around a fitted graph or search result.
  const FIT_PADDING = 28;
  // X position of a human collection that has no preset coordinate.
  const HUMAN_UNPLACED_X = 1100;
  // Vertical step between human collections that have no preset coordinate.
  const HUMAN_UNPLACED_Y_STEP = 120;
  // Horizontal step between mouse collections that have no preset coordinate.
  const MOUSE_UNPLACED_X_STEP = 200;
  // Y position of mouse collections that have no preset coordinate.
  const MOUSE_UNPLACED_Y = 520;
  // Space, in pixels, between disconnected groups when they are packed.
  const COMPONENT_GAP = 80;
  // Packed rows are about this many times wider than they are tall.
  const COMPONENT_PACK_RATIO = 1.2;

  // Font size for collection names and relationship labels.
  const FONT_SIZE = 14;
  // Halo around the collection name so it stays readable on the node color.
  const NODE_TEXT_OUTLINE_WIDTH = 2;
  // Pixels taken off each side of the node when sizing the name inside it.
  const NODE_LABEL_INSET = 10;
  // Narrowest width, in pixels, allowed for a collection name.
  const NODE_LABEL_MIN_WIDTH = 36;
  // Border width of a selected collection.
  const LIT_BORDER_WIDTH = 3;

  // Diameter of the midpoint circle where a qualifier attaches to a host arrow.
  const ANCHOR_SIZE = 8;
  // Skip moving a circle that is already within this many pixels of the midpoint.
  const ANCHOR_MOVE_THRESHOLD = 0.5;

  // Stroke width of a relationship arrow.
  const EDGE_WIDTH = 1.5;
  // Stroke width of a selected relationship arrow.
  const LIT_EDGE_WIDTH = 2.5;
  // Size of the arrowhead relative to the stroke.
  const EDGE_ARROW_SCALE = 0.8;
  // Bend control sits halfway along the relationship. 0 is the source, 1 is the target.
  const EDGE_CONTROL_WEIGHT = 0.5;
  // Widest a relationship name can be before it wraps, in pixels.
  const LABEL_MAX_WIDTH = 160;
  // Padding inside the white box behind a relationship name.
  const EDGE_LABEL_PADDING = 3;
  // Border width of the white box behind a relationship name.
  const EDGE_LABEL_BORDER_WIDTH = 1;
  // Draw order: underlay (anchors, qualifier arrows), then arrows, then labels.
  const UNDERLAY_Z_INDEX = 0;
  const EDGE_Z_INDEX = 1;
  const EDGE_LABEL_Z_INDEX = 2;
  // How far parallel arrows and overlapping qualifier arrows are offset, in pixels.
  const EDGE_OFFSET = 70;
  // Default bend, in pixels, for a human arrow that is not part of a parallel group.
  const HUMAN_CURVE_DISTANCE = 40;
  // Opacity of collections and relationships that are not part of the selection.
  const DIM_OPACITY = 0.15;
  // Curve distance of a straight arrow. Zero means no bend.
  const STRAIGHT_CURVE_DISTANCE = 0;

  // Where a human self-loop starts around its collection.
  const HUMAN_LOOP_DIRECTION = '-50deg';
  // Where a mouse self-loop starts. Negative 90 degrees opens the loop downward.
  const MOUSE_LOOP_DIRECTION = '-90deg';
  // How far a self-loop arc opens once it is sized to fit its label.
  const SELF_LOOP_SWEEP = '-120deg';

  // Estimated width of one label character, as a fraction of the font size.
  const LABEL_CHAR_WIDTH = 0.55;
  // Shortest self-loop, so a short label stays clear of its collection.
  const LOOP_MIN_STEP = 100;
  // Starting length of a self-loop before the label length is added.
  const LOOP_STEP_BASE = 28;
  // Extra self-loop length added for each wrapped line of the label.
  const LOOP_STEP_PER_LINE = 8;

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
    proteins: { x: 744, y: 143 },
    variants: { x: 208, y: 156 },
    motifs: { x: 958, y: 238 },
    complexes: { x: 459, y: 79 },
    drugs: { x: 53, y: 310 },
    genes_structure: { x: 747, y: 300 },
    transcripts: { x: 913, y: 394 },
    variants_drugs: { x: 889, y: 351 },
    coding_variants: { x: 67, y: 482 },
    mm_genes: { x: 966, y: 530 },
    genes: { x: 641, y: 462 },
    pathways: { x: 912, y: 706 },
    ontology_terms: { x: 218, y: 755 },
    proteins_proteins: { x: 108, y: 670 },
    variants_diseases: { x: 841, y: 717 },
    gene_programs: { x: 760, y: 804 },
    genomic_elements: { x: 529, y: 812 },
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
      node.position({ x: index * MOUSE_UNPLACED_X_STEP, y: MOUSE_UNPLACED_Y });
    });
  }

  function fitAll() {
    if (!graph) {
      return;
    }
    if (organismView === 'mouse') {
      fitWithLabels(graph, FIT_PADDING);
    } else {
      graph.fit(graph.elements(), FIT_PADDING);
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

  function placeSelfLoops(cy) {
    cy.edges().forEach(function (edge) {
      if (edge.data('edgeLink') || edge.source().id() !== edge.target().id()) {
        return;
      }
      const fontSize = parseFloat(edge.style('font-size')) || FONT_SIZE;
      const maxWidth = parseFloat(edge.style('text-max-width')) || LABEL_MAX_WIDTH;
      const text = edge.data('label') || '';
      const estimatedWidth = text.length * fontSize * LABEL_CHAR_WIDTH;
      const textWidth = Math.min(estimatedWidth, maxWidth);
      const lines = Math.max(1, Math.ceil(estimatedWidth / maxWidth));
      // Longer labels get a longer loop. Every loop is at least long
      // enough that a short label stays clear of its node.
      const step = Math.max(
        LOOP_MIN_STEP,
        LOOP_STEP_BASE + textWidth * LABEL_CHAR_WIDTH + lines * LOOP_STEP_PER_LINE
      );
      edge.style({
        'control-point-step-size': step,
        'loop-sweep': SELF_LOOP_SWEEP,
        'text-rotation': 'autorotate',
        'text-margin-x': 0,
        'text-margin-y': 0,
      });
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
      node.position({
        x: HUMAN_UNPLACED_X,
        y: index * HUMAN_UNPLACED_Y_STEP,
      });
    });
  }

  function packComponents(cy) {
    const components = cy.elements().components();
    if (components.length < 2) {
      return;
    }
    const gap = COMPONENT_GAP;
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
    const targetWidth = Math.max(widest, Math.sqrt(totalArea) * COMPONENT_PACK_RATIO);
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
    if (edge.data('edgeLink')) {
      const host = graph.getElementById(edge.data('targetEdge'));
      const hostText = host.length
        ? relationshipPhrase(host)
        : edge.data('targetEdge');
      const doc = graph.getElementById(edge.data('document'));
      const docLabel = doc.length ? doc.data('label') : edge.data('document');
      const name = edge.data('label');
      if (edge.data('direction') === 'to-document') {
        return hostText + ' — ' + name + ' → ' + docLabel;
      }
      return docLabel + ' — ' + name + ' → ' + hostText;
    }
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
    const edges = node.connectedEdges().filter(function (edge) {
      return !edge.data('edgeLabel');
    });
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
    elements = withEdgeLabels(withHostEdges(elements));
    const lit = withEdgeLabels(primary);
    graph.elements().removeClass('dim lit');
    graph.elements().difference(elements).addClass('dim');
    lit.addClass('lit');
  }

  function withHostEdges(elements) {
    let extra = graph.collection();
    elements.nodes().forEach(function (node) {
      if (!node.data('anchor')) {
        return;
      }
      const host = graph.getElementById(node.data('hostEdge'));
      if (host.length) {
        extra = extra.union(host).union(host.connectedNodes());
      }
    });
    return elements.union(extra);
  }

  function hostEdge(edge) {
    if (edge.data('edgeLabel')) {
      return graph.getElementById(edge.data('hostEdge'));
    }
    return edge;
  }

  function withEdgeLabels(elements) {
    let extra = graph.collection();
    elements.forEach(function (ele) {
      if (!ele.isEdge()) {
        return;
      }
      const host = hostEdge(ele);
      if (!host.length) {
        return;
      }
      extra = extra.union(host);
      const label = graph.getElementById('label::' + host.id());
      if (label.length) {
        extra = extra.union(label);
      }
    });
    graph.nodes('[edgeLabel]').forEach(function (node) {
      const host = graph.getElementById(node.data('hostEdge'));
      if (host.length && elements.intersection(host).length) {
        extra = extra.union(node);
      }
    });
    return elements.union(extra);
  }

  function separateParallelEdges(cy) {
    const groups = {};
    cy.edges().forEach(function (edge) {
      if (edge.data('edgeLabel') || edge.source().id() === edge.target().id()) {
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
        let distance = (index - mid) * EDGE_OFFSET;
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
    const visibleLinks = edgesForView(payload.edgeLinks || [], organismView);
    const linked = {};
    visibleEdges.forEach(function (edge) {
      linked[edge.source] = true;
      linked[edge.target] = true;
    });
    visibleLinks.forEach(function (link) {
      linked[link.document] = true;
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
      minZoom: MIN_ZOOM,
      maxZoom: MAX_ZOOM,
      wheelSensitivity: WHEEL_SENSITIVITY,
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            'font-size': FONT_SIZE,
            'background-color': 'data(color)',
            shape: 'data(shape)',
            width: 'data(width)',
            height: 'data(height)',
            color: '#1c2430',
            'text-outline-width': NODE_TEXT_OUTLINE_WIDTH,
            'text-outline-color': '#fafcfd',
            'text-wrap': 'wrap',
            'text-max-width': function (node) {
              return Math.max(node.data('width') - NODE_LABEL_INSET, NODE_LABEL_MIN_WIDTH);
            },
            'text-valign': 'center',
            'text-halign': 'center',
          },
        },
        {
          selector: 'node.lit',
          style: {
            'border-width': LIT_BORDER_WIDTH,
            'border-color': '#0b6e99',
          },
        },
        {
          selector: 'node[edgeLabel]',
          style: {
            width: 1,
            height: 1,
            shape: 'ellipse',
            'background-opacity': 0,
            'border-width': 0,
            'text-outline-width': 0,
            color: '#1c2430',
            'text-valign': 'center',
            'text-halign': 'center',
            'text-wrap': 'wrap',
            'text-events': 'yes',
            'text-background-color': '#ffffff',
            'text-background-opacity': 1,
            'text-background-padding': EDGE_LABEL_PADDING + 'px',
            'text-background-shape': 'roundrectangle',
            'text-border-width': EDGE_LABEL_BORDER_WIDTH,
            'text-border-color': '#c5ced6',
            'text-border-opacity': 1,
            'z-index-compare': 'manual',
            'z-index': EDGE_LABEL_Z_INDEX,
          },
        },
        {
          selector: 'node[edgeLabel].lit',
          style: {
            'text-border-color': '#0b6e99',
            'border-width': 0,
          },
        },
        {
          selector: 'node[anchor]',
          style: {
            label: '',
            'text-opacity': 0,
            width: ANCHOR_SIZE,
            height: ANCHOR_SIZE,
            shape: 'ellipse',
            'background-color': '#1c2430',
            'border-width': 0,
            'z-index-compare': 'manual',
            'z-index': UNDERLAY_Z_INDEX,
          },
        },
        {
          selector: 'edge',
          style: {
            width: EDGE_WIDTH,
            'line-color': '#8aa0ad',
            'target-arrow-color': '#8aa0ad',
            'target-arrow-shape': 'triangle',
            'curve-style': 'unbundled-bezier',
            'control-point-distances': 'data(curveDistance)',
            'control-point-weights': EDGE_CONTROL_WEIGHT,
            'arrow-scale': EDGE_ARROW_SCALE,
            'loop-direction': HUMAN_LOOP_DIRECTION,
            'loop-sweep': SELF_LOOP_SWEEP,
            'font-size': FONT_SIZE,
            color: '#1c2430',
            'text-rotation': 'autorotate',
            'text-wrap': 'wrap',
            'text-max-width': LABEL_MAX_WIDTH,
            'text-background-color': '#ffffff',
            'text-background-opacity': 1,
            'text-background-padding': EDGE_LABEL_PADDING + 'px',
            'text-background-shape': 'roundrectangle',
            'text-border-width': EDGE_LABEL_BORDER_WIDTH,
            'text-border-color': '#c5ced6',
            'text-border-opacity': 1,
            'z-index-compare': 'manual',
            'z-index': EDGE_Z_INDEX,
          },
        },
        {
          selector: 'edge[edgeLink]',
          style: {
            'line-style': 'dashed',
            'line-color': '#5c6b76',
            'target-arrow-color': '#5c6b76',
            'curve-style': 'straight',
            'text-max-width': LABEL_MAX_WIDTH,
            'z-index': UNDERLAY_Z_INDEX,
          },
        },
        {
          selector: 'edge[edgeLabel]',
          style: {
            label: 'data(label)',
            'line-opacity': 0,
            'target-arrow-shape': 'none',
            'z-index': EDGE_LABEL_Z_INDEX,
          },
        },
        {
          selector: 'edge.lit',
          style: {
            width: LIT_EDGE_WIDTH,
            'line-color': '#0b6e99',
            'target-arrow-color': '#0b6e99',
            'text-border-color': '#0b6e99',
          },
        },
        {
          selector: '.dim',
          style: {
            opacity: DIM_OPACITY,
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
      graph.edges().forEach(function (edge) {
        if (edge.data('edgeLabel')) {
          return;
        }
        if (edge.data('curveDistance') == null) {
          edge.data('curveDistance', STRAIGHT_CURVE_DISTANCE);
        }
        if (edge.source().id() === edge.target().id()) {
          edge.style({
            'loop-direction': MOUSE_LOOP_DIRECTION,
          });
        }
      });
    } else {
      graph.edges().forEach(function (edge, index) {
        if (edge.data('edgeLabel') || edge.data('curveDistance') != null ||
            edge.source().id() === edge.target().id()) {
          return;
        }
        edge.data('curveDistance', index % 2 === 0 ? HUMAN_CURVE_DISTANCE : -HUMAN_CURVE_DISTANCE);
      });
      placeHuman(graph);
    }
    placeSelfLoops(graph);
    addEdgeLinks(visibleLinks);
    addEdgeLabels(graph);
    fitAll();

    graph.on('tap', function (event) {
      if (event.target === graph) {
        clearFocus();
      }
    });
    graph.on('tap', 'node', function (event) {
      const node = event.target;
      if (node.data('edgeLabel')) {
        const host = graph.getElementById(node.data('hostEdge'));
        if (host.length) {
          focusElements(host.union(host.connectedNodes()), host);
          showEdgeDetail(host);
        }
        return;
      }
      if (node.data('anchor')) {
        const host = graph.getElementById(node.data('hostEdge'));
        if (host.length) {
          focusElements(host.union(host.connectedNodes()), host);
          showEdgeDetail(host);
        }
        return;
      }
      focusElements(node.closedNeighborhood(), node);
      showNodeDetail(node);
    });
    graph.on('tap', 'edge', function (event) {
      const edge = hostEdge(event.target);
      if (!edge.length) {
        return;
      }
      focusElements(edge.union(edge.connectedNodes()), edge);
      showEdgeDetail(edge);
    });
    graph.on('mouseover', 'node, edge', function (event) {
      const data = event.target.data();
      if (!schemaHover) {
        return;
      }
      if (data.anchor || data.edgeLabel) {
        const host = graph.getElementById(data.hostEdge);
        schemaHover.textContent = host.length
          ? relationshipPhrase(host)
          : data.hostEdge;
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

  function anchorPoint(host) {
    const point = host.midpoint();
    if (!point || !isFinite(point.x) || !isFinite(point.y)) {
      return null;
    }
    return point;
  }

  function syncEdgeAnchors() {
    if (!graph || graph.scratch('_syncingAnchors')) {
      return;
    }
    graph.scratch('_syncingAnchors', true);
    graph.nodes('[anchor]').forEach(function (anchor) {
      const host = graph.getElementById(anchor.data('hostEdge'));
      if (!host.length) {
        return;
      }
      const point = anchorPoint(host);
      if (!point) {
        return;
      }
      const current = anchor.position();
      if (Math.abs(current.x - point.x) < ANCHOR_MOVE_THRESHOLD &&
          Math.abs(current.y - point.y) < ANCHOR_MOVE_THRESHOLD) {
        return;
      }
      anchor.position(point);
    });
    graph.nodes('[edgeLabel]').forEach(function (node) {
      const host = graph.getElementById(node.data('hostEdge'));
      if (!host.length) {
        return;
      }
      const scratch = host._private.rscratch;
      if (scratch.labelX == null || scratch.labelY == null) {
        return;
      }
      const current = node.position();
      if (Math.abs(current.x - scratch.labelX) >= ANCHOR_MOVE_THRESHOLD ||
          Math.abs(current.y - scratch.labelY) >= ANCHOR_MOVE_THRESHOLD) {
        node.position({ x: scratch.labelX, y: scratch.labelY });
      }
      const angle = scratch.labelAngle || 0;
      if (node.data('labelAngle') !== angle) {
        node.data('labelAngle', angle);
        node.style('text-rotation', angle);
      }
    });
    graph.scratch('_syncingAnchors', false);
  }

  function edgeLinkClearance(linkEdge, host, documentNode) {
    const docId = documentNode.id();
    if (host.source().id() !== docId && host.target().id() !== docId) {
      return STRAIGHT_CURVE_DISTANCE;
    }
    host.midpoint();
    const points = host._private.rscratch.allpts;
    const source = linkEdge.source().position();
    const target = linkEdge.target().position();
    const vx = target.x - source.x;
    const vy = target.y - source.y;
    const length = Math.hypot(vx, vy) || 1;
    let hostSide = 0;
    if (points) {
      for (let i = 0; i < points.length; i += 2) {
        const dx = points[i] - source.x;
        const dy = points[i + 1] - source.y;
        const along = (vx * dx + vy * dy) / length;
        if (along < length * 0.15 || along > length * 0.85) {
          continue;
        }
        const side = (-vy * dx + vx * dy) / length;
        if (Math.abs(side) > Math.abs(hostSide)) {
          hostSide = side;
        }
      }
    }
    if (hostSide > 0) {
      return -EDGE_OFFSET;
    }
    return EDGE_OFFSET;
  }

  function addEdgeLinks(links) {
    (links || []).forEach(function (link) {
      const host = graph.getElementById(link.targetEdge);
      const documentNode = graph.getElementById(link.document);
      if (!host.length || !documentNode.length) {
        return;
      }
      const anchorId = 'anchor::' + link.targetEdge;
      if (!graph.getElementById(anchorId).length) {
        const point = anchorPoint(host) || { x: 0, y: 0 };
        const anchor = graph.add({
          group: 'nodes',
          data: {
            id: anchorId,
            label: '',
            anchor: true,
            hostEdge: link.targetEdge,
            width: ANCHOR_SIZE,
            height: ANCHOR_SIZE,
          },
          position: {
            x: point.x,
            y: point.y,
          },
        });
        anchor.ungrabify();
      }
      const towardDocument = link.direction === 'to-document';
      const linkEdge = graph.add({
        group: 'edges',
        data: Object.assign({
          source: towardDocument ? anchorId : link.document,
          target: towardDocument ? link.document : anchorId,
          edgeLink: true,
          curveDistance: STRAIGHT_CURVE_DISTANCE,
        }, link),
      });
      const clearance = edgeLinkClearance(linkEdge, host, documentNode);
      if (clearance !== STRAIGHT_CURVE_DISTANCE) {
        linkEdge.data('curveDistance', clearance);
        linkEdge.style('curve-style', 'unbundled-bezier');
      }
    });
    graph.on('render', syncEdgeAnchors);
    syncEdgeAnchors();
  }

  function addEdgeLabels(cy) {
    // An arrow and its name are one drawing, so a later arrow paints over an
    // earlier name. The name is drawn again above every arrow.
    cy.edges().filter(function (edge) {
      return !edge.data('edgeLabel');
    }).forEach(function (edge) {
      if (edge.source().id() === edge.target().id()) {
        addLoopLabel(cy, edge);
        return;
      }
      const labelEdge = cy.add({
        group: 'edges',
        data: {
          id: 'label::' + edge.id(),
          source: edge.data('source'),
          target: edge.data('target'),
          label: edge.data('label') || '',
          edgeLabel: true,
          hostEdge: edge.id(),
          curveDistance: edge.data('curveDistance'),
        },
      });
      labelEdge.style({
        'curve-style': edge.style('curve-style'),
        'control-point-step-size': edge.style('control-point-step-size'),
        'loop-direction': edge.style('loop-direction'),
        'loop-sweep': edge.style('loop-sweep'),
        'font-size': edge.style('font-size'),
        'text-max-width': edge.style('text-max-width'),
      });
      labelEdge.unselectify();
    });
    syncEdgeAnchors();
  }

  function addLoopLabel(cy, edge) {
    // A second loop on the same collection is drawn larger, so the name stays
    // on this loop and a text node carries the visible copy.
    edge.style({
      label: edge.data('label') || '',
      'text-opacity': 0,
    });
    edge.midpoint();
    const scratch = edge._private.rscratch;
    const labelNode = cy.add({
      group: 'nodes',
      data: {
        id: 'label::' + edge.id(),
        label: edge.data('label') || '',
        edgeLabel: true,
        hostEdge: edge.id(),
        labelAngle: scratch.labelAngle || 0,
      },
      position: {
        x: scratch.labelX != null ? scratch.labelX : scratch.midX,
        y: scratch.labelY != null ? scratch.labelY : scratch.midY,
      },
    });
    labelNode.style({
      'text-rotation': scratch.labelAngle || 0,
      'font-size': edge.style('font-size'),
      'text-max-width': edge.style('text-max-width'),
    });
    labelNode.ungrabify();
    labelNode.unselectify();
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
      if (node.data('anchor') || node.data('edgeLabel')) {
        return false;
      }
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
    const neighborhood = withEdgeLabels(withHostEdges(matches.closedNeighborhood()));
    graph.elements().difference(neighborhood).addClass('dim');
    if (fit !== false) {
      graph.fit(neighborhood, FIT_PADDING);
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

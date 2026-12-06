// Written with AI assistance.
// explicit, single-window captures; all graphs rendered locally 
// set up private browser state and controls for dataset review/capture 
(() => {
    const $ = (id) => document.getElementById(id);
    let current = null;
    let revision = null;
    let loading = false;
    let busy = false;

    // reads current state and adjusts the button controls accordingly 
    function controls() {
        const unavailable = !current || busy;
        $('capture').disabled = unavailable || !!current.armed || !!current.pending;
        $('accept').disabled = unavailable || !current.pending;
        $('discard').disabled = unavailable || !current.pending;
        $('cancel').disabled = unavailable || (!current.armed && !current.pending);
    }

    // plots selected window's signals and displays metadata + quality warnings 
    function plot() {
        const id = $('saved-window').value;
        // find record to plot, either selected saved window or current pending window
        const record = id 
        ? current.recent.find((r) => r.record_id === id) : current.pending;

        $('signal-plots').replaceChildren();

        if (!record) {
            $('plot-info').textContent = 'No window selected.';
            $('quality').textContent = '';
            return;
        }

        $('plot-info').textContent = `${record.label} · ${record.performer_id} · ${record.session_id} · ${record.split} · ${record.window.device_id} · sequence ${record.window.seq}`;
        
        $('quality').textContent = record.quality.warnings.join(' ') ||
            'No automatic flat-window warning. Inspect the plots before accepting.';
        const axes = ['ax (m/s²)', 'ay (m/s²)', 'az (m/s²)', 'gx (rad/s)', 'gy (rad/s)', 'gz (rad/s)'];
        
        axes.forEach((axis, index) => {
            const values = record.window.samples.map((row) => row[index]);
            const low = Math.min(...values), high = Math.max(...values);
            const padding = Math.max((high - low) * 0.1, 0.01);
            const min = low - padding, max = high + padding;
            const title = document.createElement('p');
            title.textContent = `${axis} · min ${low.toFixed(3)} / max ${high.toFixed(3)} · range ${(high-low).toFixed(3)}`;
            
            // each signal plot is a canvas with axes + line graph of the signal 
            const canvas = document.createElement('canvas');
            canvas.width = 820;
            canvas.height = 150;
            canvas.setAttribute('role', 'img');
            canvas.setAttribute('aria-label', `${title.textContent}. Time 0 to ${(values.length-1)/record.window.sample_rate_hz} seconds.`);
            const ctx = canvas.getContext('2d');
            
            // canvas style 
            ctx.strokeStyle = '#b1c9df';
            ctx.strokeRect(48, 10, 752, 110);
            ctx.fillStyle = '#385b7b';
            ctx.font = '12px system-ui';
            ctx.fillText(max.toFixed(2), 2, 20);
            ctx.fillText(min.toFixed(2), 2, 119);
            ctx.fillText('0 s', 48, 141);
            ctx.fillText(`${(values.length-1)/record.window.sample_rate_hz} s`, 760, 141);
            ctx.strokeStyle = '#155bd1';
            ctx.beginPath();

            // draw the signal line graph, scaling to fit the canvas
            values.forEach((value, i) => {
                const x = 48 + i / (values.length-1) * 752;
                const y = 120 - (value-min)/(max-min)*110;
                if (i === 0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
            });
            ctx.stroke();
            const panel = document.createElement('div');
            panel.className = 'signal-plot';
            panel.append(title, canvas);
            $('signal-plots').append(panel);
        });
    }

    // fetches dataset state from server and updates display accordingly
    async function load(nextRevision) {
        if (loading) return;
        loading = true;
        try {
            const response = await fetch('/api/dataset');
            const data = await response.json();

            if (!response.ok) throw Error(data.error || 'Dataset unavailable');
            const previousPending = current?.pending?.record_id;
            
            current = data;
            revision = nextRevision;
            const selected = $('saved-window').value;
            
            // rebuild saved window selection list, with most recent first and pending window at the top 
            $('saved-window').replaceChildren(new Option('Pending capture / no selection', ''));
            [...data.recent].reverse().forEach((r) => {
                $('saved-window').add(new Option(`${r.label} · ${r.performer_id} · ${r.session_id} · ${r.split} · ${r.record_id.slice(0,6)}`, r.record_id));
            });
            
            if (data.recent.some((r) => r.record_id === selected)) $('saved-window').value = selected;
            if (data.pending?.record_id !== previousPending) $('saved-window').value = '';

            // update status and counts display 
            const config = data.pending || data.armed;
            $('capture-status').textContent = data.pending
                ? `Review pending: ${config.label} · ${config.performer_id} · ${config.session_id} · ${config.split}`
                : data.armed ? `Waiting for the next valid window: ${config.label} · ${config.performer_id} · ${config.session_id} · ${config.split}`
                : 'Ready. Fill in the fields and capture one window.';
            $('dataset-counts').textContent = `${data.counts.train} accepted training windows · ${data.counts.evaluation} accepted evaluation windows`;
            $('dataset-error').textContent = '';

            // update controls and plot selected/pending window 
            controls();
            plot();
        } catch (error) {
            unavailable(error.message);
        } finally {
            loading = false;
        }
    }

    function unavailable(message = 'Dataset unavailable. Check that the server is running.') {
        current = null;
        revision = null;
        $('capture-status').textContent = 'Recording status unavailable';
        $('dataset-error').textContent = message;
        controls();
    }

    async function post(path, payload) {
        busy = true;
        controls();
        try {
            const response = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
            const result = await response.json();
            if (!response.ok) throw Error(result.error || 'Request failed');
            await load(null);
        } catch (error) {
            $('dataset-error').textContent = error.message;
        } finally {
            busy = false;
            controls();
        }
    }

    $('capture-form').onsubmit = (event) => {
        event.preventDefault();
        post('/api/dataset/arm', Object.fromEntries(new FormData(event.target)));
    };

    ['accept', 'discard', 'cancel'].forEach((action) => {
        $(action).onclick = () => post('/api/dataset/review', {action, record_id: current?.pending?.record_id});
    });

    $('saved-window').onchange = plot;
    window.updateDataset = (nextRevision) => {
        if (revision !== nextRevision) load(nextRevision);
    };
    
    window.datasetUnavailable = () => unavailable();
    controls();
    load(null);
})();

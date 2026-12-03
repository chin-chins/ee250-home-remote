// fetch server state and update the dashboard
async function refresh() {
    try {
        const response = await fetch('/api/state');
        if (!response.ok) {
            throw Error('Dashboard unavailable');
        }

        const state = await response.json();
        // passes server's dataset change marker to dataset.js so dataset display is updated when needed 
        if (window.updateDataset) window.updateDataset(state.dataset_revision);

        document.querySelector('#recording_state').textContent =
            state.recording_state;
        document.querySelector('#recording_count').textContent =
            `${state.recorded_windows} windows saved this run`;

        // connection and incoming motion
        document.querySelector('#mode').textContent = state.mode.toUpperCase();
        document.querySelector('#broker').textContent =
            state.broker_connected ? 'Connected' : 'Disconnected';
        document.querySelector('#windows').textContent = state.motion_windows;

        if (state.last_motion_at) {
            const secondsAgo = Math.max(
                0,
                Math.round(Date.now() / 1000 - state.last_motion_at)
            );
            document.querySelector('#motion').textContent =
                `${state.last_device} · ${secondsAgo}s ago · ${state.invalid_messages} rejected`;
        } else {
            document.querySelector('#motion').textContent = 
                `No valid samples received · ${state.invalid_messages} rejected`;
        }

        // output state and latest manual action
        document.querySelector('#music').textContent =
            `${state.playing ? 'Playing' : 'Paused'} · ${state.volume}%`;
        document.querySelector('#light').textContent =
            `${state.light_on ? 'On' : 'Off'} · ${state.brightness}%`;
        document.querySelector('#last').textContent = state.last_gesture
            ? `Last manual test: ${state.last_gesture}`
            : 'No gesture tested yet';
        document.querySelector('#error').textContent = '';
    } catch (error) {
        document.querySelector('#error').textContent =
            'Cannot reach the server. Check that it is running.';
        document.querySelector('#broker').textContent = 'Unknown';
        document.querySelector('#recording_state').textContent =
            'Status unavailable';
        if (window.datasetUnavailable) window.datasetUnavailable();
    }   
}
// send selected manual gesture to the server
document.querySelectorAll('button[data-gesture]').forEach((button) => {
    button.onclick = async () => {
        try {
            const response = await fetch('/api/action', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ gesture: button.dataset.gesture }),
            });

            if (!response.ok) {
                throw Error('Action failed');
            }

            await refresh();
        } catch (error) {
            document.querySelector('#error').textContent = error.message;
        }
    };
});

// load immediately, refresh once per second
refresh();
setInterval(refresh, 1000);
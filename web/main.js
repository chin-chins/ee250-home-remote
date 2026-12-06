// Written with AI assistance.

// 1. Shared dashboard state
// Track polling, queued updates, playback failures, and the selected server mode.
// Version counters keep older polling responses from overwriting newer local changes.
let refreshInProgress = false;
let localChangeVersion = 0;
let pendingServerUpdates = 0;
let serverUpdateQueue = Promise.resolve();
let playbackBlocked = false;
let currentMode = null;

// 2. Collapsible sidebar
// Apply the saved preference, or use a collapsed default on small screens.
// Only navigation appearance changes; playback and recording are unaffected.
const sidebarToggle = document.querySelector('#sidebar-toggle');

function setSidebarCollapsed(collapsed) {
    document.body.classList.toggle('sidebar-collapsed', collapsed);
    sidebarToggle.setAttribute('aria-expanded', String(!collapsed));
    const label = collapsed ? 'Expand sidebar' : 'Collapse sidebar';
    sidebarToggle.setAttribute('aria-label', label);
    sidebarToggle.title = label;
    sidebarToggle.firstElementChild.textContent = collapsed ? '›' : '‹';
}

let sidebarCollapsed = window.matchMedia('(max-width: 620px)').matches;

try {
    const saved = localStorage.getItem('gesture-sidebar-collapsed');
    if (saved !== null)
        sidebarCollapsed = saved === 'true';
} catch {
    // Use the viewport default if browser storage is unavailable.
}

setSidebarCollapsed(sidebarCollapsed);

sidebarToggle.addEventListener('click', () => {
    const collapsed = !document.body.classList.contains('sidebar-collapsed');
    setSidebarCollapsed(collapsed);
    try {
        localStorage.setItem('gesture-sidebar-collapsed', String(collapsed));
    } catch {
        // The sidebar still works when its preference cannot be saved.
    }
});

// 3. Sidebar navigation
// Keep accessible link labels and the selected navigation highlight in sync.
document.querySelectorAll('.nav-link').forEach((link) => {
    link.setAttribute('aria-label', link.title);
    link.addEventListener('click', () => {
        document.querySelectorAll('.nav-link').forEach((item) => {
            item.classList.toggle('active', item === link);
            if (item === link)
                item.setAttribute('aria-current', 'location');
            else
                item.removeAttribute('aria-current');
        });
    });
});

// 4. Connection badges
// Translate server availability into visible labels, colors, and detailed tooltips.
function setConnectionStatus(id, status) {
    const badge = document.getElementById(id);
    const online = status === 'Online' || status === 'Connected';
    const offline = status === 'Offline' || status === 'Disconnected';
    badge.dataset.status = online
        ? 'online'
        : offline
            ? 'offline'
            : 'unknown';
    badge.textContent = online
        ? 'Connected'
        : offline
            ? 'Disconnected'
            : status?.includes('no status') || status?.includes('fresh status')
                ? 'Awaiting status'
                : 'Unavailable';
    badge.title = status || 'Status unavailable';
}

// 5. Mode-specific controls
// Enable manual buttons only for the active mode and highlight its output card.
function updateModeControls(mode) {
    document.querySelectorAll('button[data-gesture]').forEach((button) => {
        button.disabled = !mode || Boolean(
            button.dataset.controlMode && button.dataset.controlMode !== mode
        );
    });

    for (const name of ['music', 'light']) {
        const active = mode === name;
        document.getElementById(`${name}-card`).dataset.active = String(active);
        document.getElementById(`${name}-mode-label`).textContent = active
            ? 'Active mode'
            : `${name === 'music' ? 'Music' : 'Light'} mode`;
        document.getElementById(`${name}-control-hint`).textContent = !mode
            ? 'Controls unavailable until the server reconnects.'
            : active
                ? 'Manual controls are ready.'
                : `Switch to ${name === 'music' ? 'Music' : 'Light'} mode to use these buttons.`;
    }
}

// 6. Expected browser player state
// Remember server-requested values so matching media events do not echo updates back.
const expectedPlayerState = {
    playing: null,
    volume: null,
    muted: null,
};

// 7. Polling and dashboard rendering
// Read server state, synchronize audio, and render the latest dashboard values.
// Skip overlapping polls and discard responses superseded by local updates.
async function refresh() {
    if (refreshInProgress || pendingServerUpdates > 0)
        return;
    refreshInProgress = true;
    const currentVersion = localChangeVersion; // capture the version at the start of this refresh

    try {
        const response = await fetch('/api/state');
        if (!response.ok) {
            throw Error('Dashboard unavailable');
        }

        const state = await response.json();
        if ((currentVersion !== localChangeVersion) || pendingServerUpdates > 0) {
            console.log(
                `Playback state changed during refresh. Current version: ${localChangeVersion}, captured version: ${currentVersion}`
            );
            return; // exit early if playback state changed during refresh
        }
        currentMode = state.mode;
        await syncMusicPlayer(state);
        if (currentVersion !== localChangeVersion || pendingServerUpdates > 0) {
            return; // exit early if playback state changed during refresh
        }

        // Let dataset.js reload only when its server revision changes.
        if (window.updateDataset)
            window.updateDataset(state.dataset_revision);

        // Recording counts and status describe this server run.
        document.querySelector('#recording_state').textContent =
            state.recording_state;
        document.querySelector('#recording_count').textContent =
            `${state.recorded_windows} windows saved this run`;

        // Render the current mode and enable its corresponding manual controls.
        document.querySelector('#mode').textContent = state.mode.toUpperCase();
        const modeCard = document.querySelector('#mode-card');
        const modeDescription = document.querySelector('#mode-description');

        modeCard.dataset.mode = state.mode;
        updateModeControls(state.mode);

        if (!state.recognition_enabled) {
            modeDescription.textContent =
                "Data collection enabled; automatic gesture actions disabled.";
        } else if (state.mode === "music") {
            modeDescription.textContent = "Gestures control play, pause, and volume.";
        } else if (state.mode === "light") {
            modeDescription.textContent = "Gestures control light on/off and brightness.";
        }

        // Broker connectivity is separate from each device's availability.
        setConnectionStatus(
            'broker',
            state.broker_connected ? 'Connected' : 'Disconnected'
        );
        document.querySelector('#windows').textContent = state.motion_windows;

        // Use laptop reception time to show how recently motion arrived.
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

        // Requested light settings stay separate from device-reported output.
        updateMusicDisplay();

        document.querySelector('#light').textContent =
            `${state.light_on ? 'On' : 'Off'} · ${state.brightness}%`;
        document.querySelector('#light-status').textContent =
            state.light_status;

        setConnectionStatus('remote-status', state.remote_status);
        setConnectionStatus('light-node-status', state.light_node_status);
        document.querySelector('#brightness-meter').value = state.brightness;
        document.querySelector('#brightness-meter').textContent =
            `${state.brightness}%`;
        document.querySelector('#brightness-value').textContent =
            `${state.brightness}%`;

        const reported = state.light_reported;
        document.querySelector('#light-reported').textContent = reported
            ? `Last reported: ${reported.on ? 'On' : 'Off'} · ${reported.brightness}% · PWM ${reported.duty}/${reported.duty_max} · ${reported.device_id}${reported.retained ? ' (stored report)' : ''}`
            : 'No output state received';

        // A prediction can be processed, rejected, or blocked by the gesture gate.
        const recognition = state.last_recognition;
        const lastDisplay = document.querySelector('#last');

        if (!state.recognition_enabled) {
            lastDisplay.textContent =
                'Recording-only mode: recognition disabled; data collection available';
        } else if (recognition === null) {
            lastDisplay.textContent = 'No live gesture recognized yet';
        } else {
            const distance = recognition.distance.toFixed(3);
            const action = recognition.action ?? 'No action';

            const description = recognition.status === "rejected"
                ? "Rejected uncertain motion"
                : `Recognized: ${recognition.label}`;

            lastDisplay.textContent =
                `${description} · DTW distance: ${distance} · Requested action: ${action}
                · Status: ${recognition.status}`;
        }

        document.querySelector('#error').textContent = '';
    } catch (error) {
        // Disable server-dependent actions and mark displayed statuses unavailable.
        document.querySelector('#error').textContent =
            'Cannot reach the server. Check that it is running.';
        currentMode = null;
        updateModeControls(null);
        for (const id of ['broker', 'remote-status', 'light-node-status']) {
            setConnectionStatus(id, 'Status unavailable');
        }
        document.querySelector('#light-status').textContent = 'Output confirmation unavailable';
        document.querySelector('#recording_state').textContent =
            'Status unavailable';
        if (window.datasetUnavailable)
            window.datasetUnavailable();
    } finally {
        refreshInProgress = false;
    }
}

// 8. Actual music-player display
// Read the browser audio element rather than assuming requested playback succeeded.
function updateMusicDisplay() {
    if (!audioPlayer.currentSrc && !audioPlayer.src) {
        document.querySelector('#music').textContent = "No file selected";
    } else {
        const playing = !audioPlayer.paused;
        const vol = Math.round(audioPlayer.volume * 100);
        let muted;

        // Zero volume and explicit mute both count as muted in the display.
        if (audioPlayer.muted || vol === 0) {
            muted = 'Muted';
        } else {
            muted = 'Unmuted';
        };

        document.querySelector('#music').textContent =
            `${playing ? 'Playing' : 'Paused'} · ${vol}% · ${muted}`;
    }
}

// 9. Audio elements and selected-file state
// Cache the player controls and retain the current local object URL for cleanup.
const audioFile = document.querySelector('#audio-file');
const audioPlayer = document.querySelector('#audio-player');
const audioStatus = document.querySelector('#audio-status');
const reportingStatus = document.querySelector('#reporting-status');
let currentAudioURL = null;

// 10. Local audio-file selection
// Pause the old track, release its URL, load the new file, and report paused playback.
audioFile.addEventListener('change', async () => {
    const file = audioFile.files[0];
    if (!file) {
        return;
    }
    playbackBlocked = false;
    const file_stripped = file.name.replace(/\.[^/.]+$/, ""); // remove file extension

    audioPlayer.pause();
    if (currentAudioURL) {
        URL.revokeObjectURL(currentAudioURL);
    }

    currentAudioURL = URL.createObjectURL(file);
    audioPlayer.src = currentAudioURL;
    audioPlayer.load();

    expectedPlayerState.playing = false;
    audioStatus.textContent = `Selected file: ${file_stripped}`;
    updateMusicDisplay();

    await reportPlayerUpdate({ playing: false });
});

// 11. Browser media events
// Report user-driven playback changes while ignoring values already expected from the server.
audioPlayer.addEventListener('play', async () => {
    updateMusicDisplay();
    console.log('Audio player event: play');
    const actualPlaying = !audioPlayer.paused; // read actual state

    if (actualPlaying === expectedPlayerState.playing)
        return;

    expectedPlayerState.playing = actualPlaying;
    await reportPlayerUpdate({ playing: actualPlaying });
});

// Pausing through the browser controls must also reach the server.
audioPlayer.addEventListener('pause', async () => {
    updateMusicDisplay();
    console.log('Audio player event: pause');
    const actualPlaying = !audioPlayer.paused;

    if (actualPlaying === expectedPlayerState.playing)
        return;

    expectedPlayerState.playing = actualPlaying;
    await reportPlayerUpdate({ playing: actualPlaying });
});

// Track completion reports actual playback state just like other player events.
audioPlayer.addEventListener('ended', async () => {
    updateMusicDisplay();
    console.log('Audio player event: ended');
    const actualPlaying = !audioPlayer.paused;

    if (actualPlaying === expectedPlayerState.playing)
        return;

    expectedPlayerState.playing = actualPlaying;
    await reportPlayerUpdate({ playing: actualPlaying });
});

// Report only volume or mute fields that changed from the expected values.
audioPlayer.addEventListener('volumechange', async () => {
    updateMusicDisplay();
    const actualVol = Math.round(audioPlayer.volume * 100);
    const muted = audioPlayer.muted;

    const update = {};

    if (actualVol !== expectedPlayerState.volume) {
        update.volume = actualVol;
        expectedPlayerState.volume = actualVol;
    }

    if (muted !== expectedPlayerState.muted) {
        update.muted = muted;
        expectedPlayerState.muted = muted;
    }

    if (Object.keys(update).length > 0)
        await reportPlayerUpdate(update);
});

// Stop automatic playback retries after a file-loading or decoding error.
audioPlayer.addEventListener('error', async () => {
    playbackBlocked = true;
    expectedPlayerState.playing = false;
    updateMusicDisplay();
    audioStatus.textContent = "Cannot load this audio file, select another file.";
    await reportPlayerUpdate({ playing: false });
});

// 12. Player-state reporting
// Send browser playback changes through the same serialized queue as manual actions.
async function reportPlayerUpdate(state) {
    const update = JSON.stringify(state);

    return enqueueServerUpdate(async () => {
        const response = await fetch('/api/player-state', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: update,
        });

        if (!response.ok) {
            throw Error('Failed to report playback state to server');
        }

    });
};

// 13. Apply server state to the browser player
// Synchronize volume, mute, and playback; report missing files or playback failures.
// A failed play attempt stays blocked until the user deliberately retries or selects a file.
async function syncMusicPlayer(state) {
    expectedPlayerState.volume = state.volume; // remember expected volume
    expectedPlayerState.muted = state.muted; // remember expected mute
    audioPlayer.volume = state.volume / 100; // convert server vol to 0-1 range for audio element
    audioPlayer.muted = state.muted;

    if (!audioFile.files[0]) {
        audioStatus.textContent = "Select an audio file.";
        if (state.playing === true) {
            expectedPlayerState.playing = false;
            await reportPlayerUpdate({ playing: false });
        }
        return; // return without attempting playback
    }

    expectedPlayerState.playing = state.playing;

    try {
        if (state.playing && audioPlayer.paused && !playbackBlocked) {
            await audioPlayer.play();
        } else if (!state.playing && !audioPlayer.paused) {
            audioPlayer.pause();
        }
    } catch (error) {
        playbackBlocked = true;
        audioStatus.textContent = 'Error syncing audio playback: ' + error.message;
        expectedPlayerState.playing = false;
        await reportPlayerUpdate({ playing: false });
    }
}

// 14. Serialized server updates
// Process requests in order and pause polling while updates are pending.
// Failures update the feedback label; requests are not automatically retried.
function enqueueServerUpdate(operation) {
    localChangeVersion++;
    pendingServerUpdates++;

    serverUpdateQueue = serverUpdateQueue.then(async () => {
        try {
            reportingStatus.textContent = 'Sending server update...';
            await operation();
            reportingStatus.textContent = 'Server update confirmed.';
        } catch (error) {
            reportingStatus.textContent =
                'Server update failed; browser and server state may differ. ' + error.message;
        } finally {
            pendingServerUpdates--;
            if (pendingServerUpdates === 0) {
                console.log(`All playback reports completed. Current version: ${localChangeVersion}`);
            }
        }
    });

    return serverUpdateQueue;
}

// 15. Manual gesture buttons
// Send mode, music, or light actions to the server, then refresh the displayed state.
document.querySelectorAll('button[data-gesture]').forEach((button) => {
    button.onclick = async () => {
        if (button.dataset.controlMode && button.dataset.controlMode !== currentMode)
            return;
        if (button.dataset.gesture === 'toggle' && currentMode === 'music') {
            playbackBlocked = false;
        }

        await enqueueServerUpdate(async () => {
            const response = await fetch('/api/action', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ gesture: button.dataset.gesture }),
            });

            if (!response.ok) {
                throw Error('Action failed');
            }
        });

        await refresh();
    };
});

// 16. Startup and refresh timer
// Initialize the music label, fetch the first snapshot, and poll once per second.
updateMusicDisplay();
refresh();
setInterval(refresh, 1000);

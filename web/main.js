// Written with AI assistance.
// flag to ensure only one refresh is in progress at a time 
let refreshInProgress = false;
// increases whenever playback report starts 
let localChangeVersion = 0; 
// counts playback reports that haven't finished 
let pendingServerUpdates = 0; 
let serverUpdateQueue = Promise.resolve();
// flag for blocking music playback 
let playbackBlocked = false;
// saves current mode
let currentMode = null;

const expectedPlayerState = {
    playing: null,
    volume: null,
    muted: null,
};

// fetch server state and update the dashboard
async function refresh() {
    if (refreshInProgress || pendingServerUpdates > 0) return;
    refreshInProgress = true;
    const currentVersion = localChangeVersion; // capture the version at the start of this refresh
    
    try {
        const response = await fetch('/api/state');
        if (!response.ok) {
            throw Error('Dashboard unavailable');
        }
        
        const state = await response.json();
        if ((currentVersion !== localChangeVersion) || pendingServerUpdates > 0) {
            console.log(`Playback state changed during refresh. Current version: ${localChangeVersion}, captured version: ${currentVersion}`);
            return; // exit early if playback state changed during refresh 
        }
        currentMode = state.mode; 
        // sync music player volume and playback state with server state
        await syncMusicPlayer(state);
        if (currentVersion !== localChangeVersion || pendingServerUpdates > 0) {
            return; // exit early if playback state changed during refresh
        }

        // passes server's dataset change marker to dataset.js so dataset display is updated when needed 
        if (window.updateDataset) window.updateDataset(state.dataset_revision);

        document.querySelector('#recording_state').textContent =
            state.recording_state;
        document.querySelector('#recording_count').textContent =
            `${state.recorded_windows} windows saved this run`;

        // connection and incoming motion
        document.querySelector('#mode').textContent = state.mode.toUpperCase();
        const modeCard = document.querySelector('#mode-card');
        const modeDescription = document.querySelector('#mode-description');

        modeCard.dataset.mode = state.mode;

        if (!state.recognition_enabled) {
            modeDescription.textContent = 
                "Data collection enabled; automatic gesture actions disabled."
        } else if (state.mode === "music"){
            modeDescription.textContent = "Gestures control play, pause, and volume.";
        }
        else if (state.mode === "light") {
            modeDescription.textContent = "Gestures control light on/off and brightness.";
        }
        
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
        updateMusicDisplay();
        
        document.querySelector('#light').textContent =
            `${state.light_on ? 'On' : 'Off'} · ${state.brightness}%`;
        document.querySelector('#light-status').textContent =
            state.light_status;
        document.querySelector('#remote-status').textContent = `Remote: ${state.remote_status}`;
        document.querySelector('#light-node-status').textContent = `Light node: ${state.light_node_status}`;
        const reported = state.light_reported;
        document.querySelector('#light-reported').textContent = reported
            ? `Last reported: ${reported.on ? 'On' : 'Off'} · ${reported.brightness}% · PWM ${reported.duty}/${reported.duty_max} · ${reported.device_id}${reported.retained ? ' (stored report)' : ''}`
            : 'No output state received';

        const recognition = state.last_recognition
        const lastDisplay = document.querySelector('#last')

        if (!state.recognition_enabled) {
            lastDisplay.textContent = 
                'Recording-only mode: recognition disabled; data collection available'
        } else if (recognition === null) {
            lastDisplay.textContent = 'No live gesture recognized yet';
        }
        else {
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
    } 
    
    catch (error) {
        document.querySelector('#error').textContent =
            'Cannot reach the server. Check that it is running.';
        document.querySelector('#broker').textContent = 'Unknown';
        document.querySelector('#remote-status').textContent = 'Remote: status unavailable';
        document.querySelector('#light-node-status').textContent = 'Light node: status unavailable';
        document.querySelector('#light-status').textContent = 'Output confirmation unavailable';
        document.querySelector('#recording_state').textContent =
            'Status unavailable';
        if (window.datasetUnavailable) window.datasetUnavailable();
    }

    finally {
        refreshInProgress = false;
    }   
}

function updateMusicDisplay() {
    if (!audioPlayer.currentSrc && !audioPlayer.src){
            document.querySelector('#music').textContent =
                "No file selected";
    }
    else{
        const playing = !audioPlayer.paused;
        const vol = Math.round(audioPlayer.volume * 100);
        let muted;

        // makes it so that using dashboard controls will also show muted 
        if (audioPlayer.muted || vol === 0) {
            muted = 'Muted';
        } else {
            muted = 'Unmuted';
        };

        document.querySelector('#music').textContent =
        `${playing ? 'Playing' : 'Paused'} · ${vol}% · ${muted}`;
    }
}

// audio player setup
const audioFile = document.querySelector('#audio-file');
const audioPlayer = document.querySelector('#audio-player');
const audioStatus = document.querySelector('#audio-status');
const reportingStatus = document.querySelector('#reporting-status');
let currentAudioURL = null;

// listener for if audio file is changed
audioFile.addEventListener('change', async () => {
    const file = audioFile.files[0];
    if (!file) {
        return;
    }
    playbackBlocked = false;
    const file_stripped = file.name.replace(/\.[^/.]+$/, ""); // remove file extension

    // pause and reset audio player if new file selected 
    audioPlayer.pause();
    if (currentAudioURL) {
        URL.revokeObjectURL(currentAudioURL);
    }

    currentAudioURL = URL.createObjectURL(file);
    audioPlayer.src = currentAudioURL;
    audioPlayer.load();
    
    expectedPlayerState.playing = false;
    // update audio player status paragraph
    audioStatus.textContent = `Selected file: ${file_stripped}`;
    updateMusicDisplay();

    await reportPlayerUpdate({playing: false});
});

// add event listeners to audio player to update server state when user interacts with it 
audioPlayer.addEventListener('play', async () => {
    updateMusicDisplay();
    // log event name and whether playing/paused 
    console.log('Audio player event: play');
    const actualPlaying = !audioPlayer.paused; // read actual state 

    // check it matches the expected state, if yes, nothing to report 
    if (actualPlaying === expectedPlayerState.playing ) return;

    expectedPlayerState.playing = actualPlaying; 
    await reportPlayerUpdate({playing: actualPlaying});
});

audioPlayer.addEventListener('pause', async () => {
    updateMusicDisplay();
    // log event name and whether playing/paused 
    console.log('Audio player event: pause');
    const actualPlaying = !audioPlayer.paused;

    if (actualPlaying === expectedPlayerState.playing) return;

    expectedPlayerState.playing = actualPlaying;
    await reportPlayerUpdate({playing: actualPlaying});
});

audioPlayer.addEventListener('ended', async () => {
    updateMusicDisplay();
    // log event name and whether playing/paused/ended 
    console.log('Audio player event: ended');
    const actualPlaying = !audioPlayer.paused;

    if (actualPlaying === expectedPlayerState.playing) return;

    expectedPlayerState.playing = actualPlaying;
    await reportPlayerUpdate({playing: actualPlaying});
});

audioPlayer.addEventListener('volumechange', async () => {
    updateMusicDisplay();
    const actualVol = Math.round(audioPlayer.volume * 100);
    const muted = audioPlayer.muted;

    const update = {};

    if (actualVol !== expectedPlayerState.volume){
        // add vol to update 
        update.volume = actualVol;
        // remember new expected vol 
        expectedPlayerState.volume = actualVol;
    }

    if (muted !== expectedPlayerState.muted){
        update.muted = muted;
        expectedPlayerState.muted = muted;
    }

    if (Object.keys(update).length > 0) await reportPlayerUpdate(update);
});

audioPlayer.addEventListener('error', async () => {
    playbackBlocked = true;
    expectedPlayerState.playing = false;
    updateMusicDisplay();
    audioStatus.textContent = "Cannot load this audio file, select another file.";
    await reportPlayerUpdate({playing: false});
});

// reporting playback state to server 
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

// apply server state to browser audio player
async function syncMusicPlayer(state) {
    expectedPlayerState.volume = state.volume; // remember expected volume
    expectedPlayerState.muted = state.muted; // remember expected mute 
    audioPlayer.volume = state.volume / 100; // convert server vol to 0-1 range for audio element 
    audioPlayer.muted = state.muted;

    if (!audioFile.files[0]){
        audioStatus.textContent = "Select an audio file.";
        if (state.playing === true){
            expectedPlayerState.playing = false;
            await reportPlayerUpdate({playing: false});
        }
        return; // return without attempting playback 
    }

    expectedPlayerState.playing = state.playing;

    try {
        if (state.playing && audioPlayer.paused && !playbackBlocked) {
            await audioPlayer.play();
        }
        else if (!state.playing && !audioPlayer.paused) {
            audioPlayer.pause();
        }
    }
    catch (error) {
        playbackBlocked = true;
        audioStatus.textContent = 'Error syncing audio playback: ' + error.message;
        expectedPlayerState.playing = false;
        await reportPlayerUpdate({playing: false});
    }
}

function enqueueServerUpdate(operation) {
    localChangeVersion++;
    pendingServerUpdates++;

    serverUpdateQueue = serverUpdateQueue.then(async () => {
        try {
            reportingStatus.textContent = 'Sending server update...';
            await operation();
            reportingStatus.textContent = 'Server update confirmed.';
        }
        catch (error) {
            reportingStatus.textContent = 'Server update failed; browser and server state may differ. ' + error.message;
        }
        finally{
            pendingServerUpdates--;
            if (pendingServerUpdates === 0) {
                console.log(`All playback reports completed. Current version: ${localChangeVersion}`);
            }
        }
    });

    return serverUpdateQueue;
}

// send selected manual gesture to the server
document.querySelectorAll('button[data-gesture]').forEach((button) => {
    button.onclick = async () => {
        if (button.dataset.gesture === 'toggle' && currentMode === 'music') {
            playbackBlocked = false;
        }
        
        await enqueueServerUpdate(async () => {
            // send the gesture to the server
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

// load immediately, refresh once per second
updateMusicDisplay();
refresh();
setInterval(refresh, 1000);

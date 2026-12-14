// Serve the API from the same host as the UI, so it works on whatever nip.io host the node got.
window.spinnakerSettings.gateUrl = window.location.origin + '/api/v1';
window.spinnakerSettings.authEnabled = true;

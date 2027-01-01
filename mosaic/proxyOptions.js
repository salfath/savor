let webserver_port = 8000;
try {
	webserver_port = require('../../../sites/common_site_config.json').webserver_port || 8000;
} catch {
	// Canonical repo builds sit outside the bench, so the sites folder may be absent.
}

export default {
	'^/(app|api|assets|files)': {
		target: `http://localhost:${webserver_port}`,
		ws: true,
		router: function(req) {
			const site_name = req.headers.host.split(':')[0];
			return `http://${site_name}:${webserver_port}`;
		}
	}
};

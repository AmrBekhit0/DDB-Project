from __future__ import annotations

import logging
from flask import Flask, jsonify
from .config import config
from .routes.api import api


def create_app() -> Flask:
    app = Flask(__name__)

    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    @app.get("/")
    def index():
        return jsonify({
            "service": "Distributed Banking Transfer System",
            "database": "CockroachDB v23.1 (distributed)",
            "endpoints": {
                "health": "/api/health",
                "accounts": "/api/accounts",
                "transfers": "/api/transfers",
            }
        })

    app.register_blueprint(api, url_prefix="/api")
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host=config.api_host, port=config.api_port, debug=False)

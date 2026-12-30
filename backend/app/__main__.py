"""python -m app: serves the API and the built interface on this computer only."""
import os

import uvicorn

if __name__ == "__main__":
    # 127.0.0.1 is fixed on purpose. Upstox data is for the account holder's private use,
    # and this API has no login, so it must not be exposed to a network.
    uvicorn.run("app.main:app", host="127.0.0.1", port=int(os.environ.get("ATA_PORT", 8000)), log_level="info")

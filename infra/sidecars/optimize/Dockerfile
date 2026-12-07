# Serving-layer sandbox for the optimization ladder steps (d)-(f): the lma-python runtime
# plus the Redis client and AES-GCM. Built once with network (`make opt-image`); every run
# is offline (`--network none`, unix sockets only).
FROM lma-python:3.12
RUN pip install --no-cache-dir redis==5.2.1 cryptography==44.0.0 >/dev/null

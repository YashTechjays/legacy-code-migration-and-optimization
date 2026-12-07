# Rector (dry run only) as a reviewer of PHP 5.x -> 8.x upgrade needs.
# Network only at build time; `lma rector` runs it with --network none on a read-only
# mount and `process --dry-run --output-format=json`: it never writes the client's code.
# The config (level sets up to the target PHP version) is written by lma/adapters/php/rector.py.
FROM composer:2.11.3 AS build
RUN mkdir -p /opt/rector && cd /opt/rector \
 && composer require --no-interaction --no-progress rector/rector:2.9.3

FROM php:8.3.37-cli
COPY --from=build /opt/rector /opt/rector
RUN printf 'memory_limit=2G\n' > /usr/local/etc/php/conf.d/lma.ini \
 && /opt/rector/vendor/bin/rector --version
ENTRYPOINT ["/opt/rector/vendor/bin/rector"]

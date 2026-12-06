# PHPStan with the strict rules (loose comparisons, truthiness, non-strict calls), D25.
# Network only at build time; analysis runs with --network none on a read-only mount.
# The strict rules are included by the config LMA writes (lma/adapters/php/phpstan.py).
FROM ghcr.io/phpstan/phpstan:2.4.0
RUN composer global require --no-interaction --no-progress phpstan/phpstan-strict-rules:2.1.3 \
 && test -f /composer/vendor/phpstan/phpstan-strict-rules/rules.neon \
 && phpstan --version

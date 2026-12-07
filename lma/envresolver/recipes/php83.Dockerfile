# Xdebug 3.5.3 is installed but NOT loaded: a traced recording loads it per run
# (`-d zend_extension=/opt/lma/xdebug.so -d xdebug.mode=trace`, lma/modeb/trace.py).
FROM php:8.3-cli
RUN docker-php-ext-install mysqli pdo_mysql >/dev/null \
 && printf 'pdo_mysql.default_socket=/run/mysqld/mysqld.sock\nmysqli.default_socket=/run/mysqld/mysqld.sock\ndate.timezone=UTC\n' > /usr/local/etc/php/conf.d/lma.ini \
 && pecl install xdebug-3.5.3 >/dev/null \
 && mkdir -p /opt/lma && cp "$(php -r 'echo ini_get("extension_dir");')/xdebug.so" /opt/lma/xdebug.so \
 && php -d zend_extension=/opt/lma/xdebug.so -d xdebug.mode=trace -r 'exit(function_exists("xdebug_start_trace") ? 0 : 1);'

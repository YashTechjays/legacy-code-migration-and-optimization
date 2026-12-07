# PHP 5.6 with the removed mysql_* extension (legacy apps). EOL runtime: sandbox only.
# Xdebug 2.5.5 (the last for PHP 5.6, source pinned by checksum) is installed but NOT
# loaded: a traced recording loads it per run (`-d zend_extension=/opt/lma/xdebug.so`,
# lma/modeb/trace.py), so untraced recordings are unchanged.
FROM php:5.6-cli
ADD --checksum=sha256:72108bf2bc514ee7198e10466a0fedcac3df9bbc5bd26ce2ec2dafab990bf1a4 \
    https://xdebug.org/files/xdebug-2.5.5.tgz /tmp/xdebug.tgz
RUN docker-php-ext-install mysql mysqli pdo_mysql >/dev/null \
 && printf 'mysql.default_socket=/run/mysqld/mysqld.sock\npdo_mysql.default_socket=/run/mysqld/mysqld.sock\nmysqli.default_socket=/run/mysqld/mysqld.sock\ndate.timezone=UTC\n' > /usr/local/etc/php/conf.d/lma.ini \
 && mkdir -p /tmp/xdebug /opt/lma && tar -xzf /tmp/xdebug.tgz -C /tmp/xdebug \
 && cd /tmp/xdebug/xdebug-2.5.5 && phpize >/dev/null && ./configure --enable-xdebug >/dev/null \
 && make -j2 >/dev/null && cp modules/xdebug.so /opt/lma/xdebug.so \
 && cd / && rm -rf /tmp/xdebug /tmp/xdebug.tgz \
 && php -d zend_extension=/opt/lma/xdebug.so -r 'exit(function_exists("xdebug_start_trace") ? 0 : 1);'

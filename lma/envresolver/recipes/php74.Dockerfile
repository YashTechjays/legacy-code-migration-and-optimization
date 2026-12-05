FROM php:7.4-cli
RUN docker-php-ext-install mysqli pdo_mysql >/dev/null \
 && printf 'pdo_mysql.default_socket=/run/mysqld/mysqld.sock\nmysqli.default_socket=/run/mysqld/mysqld.sock\ndate.timezone=UTC\n' > /usr/local/etc/php/conf.d/lma.ini

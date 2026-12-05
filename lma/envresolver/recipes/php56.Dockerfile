# PHP 5.6 with the removed mysql_* extension (legacy apps). EOL runtime: sandbox only.
FROM php:5.6-cli
RUN docker-php-ext-install mysql mysqli pdo_mysql >/dev/null \
 && printf 'mysql.default_socket=/run/mysqld/mysqld.sock\npdo_mysql.default_socket=/run/mysqld/mysqld.sock\nmysqli.default_socket=/run/mysqld/mysqld.sock\ndate.timezone=UTC\n' > /usr/local/etc/php/conf.d/lma.ini

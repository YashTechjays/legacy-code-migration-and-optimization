<?php

declare(strict_types=1);

namespace Shop;

// Negative control for `lma rector`: modern PHP 8.2 code that must not be reported.
final readonly class Price
{
    public function __construct(
        private int $cents,
    ) {
    }

    public function cents(): int
    {
        return $this->cents;
    }

    public function label(?string $currency): string
    {
        $unit = $currency ?? 'EUR';

        return match ($unit) {
            'EUR' => sprintf('%d.%02d EUR', intdiv($this->cents, 100), $this->cents % 100),
            default => sprintf('%d %s', $this->cents, $unit),
        };
    }
}

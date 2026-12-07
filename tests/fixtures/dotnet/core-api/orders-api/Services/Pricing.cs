using OrdersApi.Models;

namespace OrdersApi.Services;

public interface IPricing
{
    QuoteDto Quote(decimal price, int qty, decimal taxRate, decimal discountPct);
    decimal GrossUnit(decimal unitPrice, decimal taxRate);
}

public class Pricing : IPricing
{
    public QuoteDto Quote(decimal price, int qty, decimal taxRate, decimal discountPct)
    {
        var unit = Math.Round(price, 2); // banker's rounding (MidpointRounding.ToEven)
        var subtotal = unit * qty;
        var discount = Math.Round(subtotal * discountPct / 100m, 2, MidpointRounding.AwayFromZero);
        var net = subtotal - discount;
        var tax = Math.Round(net * taxRate, 2);
        return new QuoteDto(unit, qty, subtotal, discount, tax, net + tax,
            discountPct > 0 ? "promo" : null);
    }

    public decimal GrossUnit(decimal unitPrice, decimal taxRate) =>
        Math.Round(unitPrice * (1 + taxRate / 100m), 2);
}

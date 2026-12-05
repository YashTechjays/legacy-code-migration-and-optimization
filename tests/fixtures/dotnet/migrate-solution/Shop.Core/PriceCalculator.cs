using System;
using System.Linq;

namespace Shop.Core
{
    // PriceCalculator and DiscountPolicy call each other: a two-class dependency cycle.
    public class PriceCalculator
    {
        public decimal Total(Order order)
        {
            var sum = order.Lines.Sum();
            return new DiscountPolicy().Apply(this, sum);
        }

        public decimal Round(decimal amount)
        {
            return Math.Round(amount, 2, MidpointRounding.AwayFromZero);
        }
    }
}

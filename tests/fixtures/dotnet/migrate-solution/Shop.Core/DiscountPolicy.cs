namespace Shop.Core
{
    public class DiscountPolicy
    {
        public decimal Apply(PriceCalculator calc, decimal amount)
        {
            var discounted = amount > 100m ? amount * 0.9m : amount;
            return calc.Round(discounted);
        }
    }
}

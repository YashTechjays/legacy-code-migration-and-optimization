# Catch-up catchup-demo/shop

Legacy b8b04793ab20 .. 60f981ffdce4, 1 commit(s); agent cost $0.00

| unit | action | status before | outcome | files |
|---|---|---|---|---|
| Shop.Web | carry | gated | carried over | Shop.Web/Checkout.aspx.cs |
| (schema) | schema |  | schema change: a person must review it (never ported automatically) | db/002_add_tax.sql |
| Shop.Core | port | verified | compiles | Shop.Core/DiscountPolicy.cs, Shop.Core/Shop.Core.csproj, Shop.Core/Tax.cs |
| Shop.Core.Tests | port | verified | verified | Shop.Core.Tests/PriceCalculatorTests.cs |

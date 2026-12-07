using Microsoft.EntityFrameworkCore;
using OrdersApi.Data;
using OrdersApi.Services;

var builder = WebApplication.CreateBuilder(args);

var cs = builder.Configuration.GetConnectionString("Shop")
         ?? throw new InvalidOperationException("ConnectionStrings:Shop is not set");

builder.Services.AddControllers();
builder.Services.AddDbContext<ShopDbContext>(o =>
    o.UseMySql(cs, new MariaDbServerVersion(new Version(11, 4))));
builder.Services.AddSingleton<IPricing, Pricing>();
builder.Services.AddScoped<ICustomerStats, CustomerStats>();

var app = builder.Build();
app.MapControllers();
app.Run();

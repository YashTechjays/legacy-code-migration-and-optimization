using System.ComponentModel.DataAnnotations.Schema;
using System.Data.Entity;

namespace LegacyOrders.Data
{
    // Entity Framework 6: three ways to name a table.
    public class ShopContext : DbContext
    {
        public DbSet<Order> Orders { get; set; }            // ToTable("orders") below
        public DbSet<Customer> Customers { get; set; }      // [Table("customers")]
        public DbSet<AuditEntry> AuditEntries { get; set; } // convention: AuditEntries

        protected override void OnModelCreating(DbModelBuilder modelBuilder)
        {
            modelBuilder.Entity<Order>().ToTable("orders");
        }
    }

    public class Order
    {
        public int Id { get; set; }
    }

    [Table("customers")]
    public class Customer
    {
        public int Id { get; set; }
    }

    public class AuditEntry
    {
        public int Id { get; set; }
    }
}

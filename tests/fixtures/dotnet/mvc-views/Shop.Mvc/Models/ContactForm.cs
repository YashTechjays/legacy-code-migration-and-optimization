using System.ComponentModel.DataAnnotations;

namespace Shop.Mvc.Models
{
    public class ContactForm
    {
        public int Id { get; set; }

        [Required]
        public string Email { get; set; }

        public string Topic { get; set; }

        [Required]
        public string Message { get; set; }
    }
}

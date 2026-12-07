using System.Web;
using System.Web.Mvc;

namespace Shop.Mvc.Helpers
{
    public static class HtmlExtensions
    {
        public static MvcHtmlString Badge(this HtmlHelper html, string text)
        {
            return MvcHtmlString.Create("<span class=\"badge\">" + HttpUtility.HtmlEncode(text) + "</span>");
        }
    }
}

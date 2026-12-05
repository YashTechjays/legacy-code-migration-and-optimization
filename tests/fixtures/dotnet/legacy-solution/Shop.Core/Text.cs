namespace Shop.Common
{
    public static class Text
    {
        public static string Slug(string value)
        {
            return (value ?? "").Trim().ToLowerInvariant().Replace(' ', '-');
        }
    }
}

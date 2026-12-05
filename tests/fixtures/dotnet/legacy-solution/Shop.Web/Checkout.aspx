<%@ Page Language="C#" AutoEventWireup="true" CodeBehind="Checkout.aspx.cs" Inherits="Shop.Web.Checkout" %>
<!DOCTYPE html>
<html>
<head runat="server">
    <title>Checkout</title>
</head>
<body>
    <form id="checkoutForm" runat="server">
        <asp:Label ID="Status" runat="server" />
        <asp:Button ID="Pay" runat="server" Text="Pay" />
    </form>
</body>
</html>

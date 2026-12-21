public class OrderService
{
    public decimal GetTotal(int orderId)
    {
        // BUG: blocking on async code can deadlock
        var order = _repo.GetOrderAsync(orderId).Result;
        return order.Total;
    }

    public void Save(Order order)
    {
        try { _repo.Save(order); }
        catch { }   // BUG: empty catch
    }

    public string FindSql(string name)
    {
        return "SELECT * FROM Orders WHERE Customer = '" + name + "'";   // BUG: SQL injection
    }
}

public class MiEstrategia : Strategy
{
    private SMA smaFast;
    protected override void OnStateChange()
    {
        if (State == State.SetDefaults) { Name = "MiEstrategia"; Calculate = Calculate.OnEachTick; }
        else if (State == State.DataLoaded)
        {
            AddDataSeries(Data.BarsPeriodType.Minute, 15);
            smaFast = SMA(Close, 10);
        }
    }
    protected override void OnBarUpdate()
    {
        if (Close[0] > smaFast[0] && Closes[1][0] > Closes[1][1])
            EnterLong("Entrada");
        SetStopLoss(CalculationMode.Ticks, 8);
        if (Close[0] < smaFast[0]) ExitLong("Salida", "EntradaX");
    }
}

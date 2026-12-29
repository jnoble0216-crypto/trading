// A small stand-in for NinjaTrader, only to compile OrbRetest15.cs and replay bars through it.
// It fills at the next open and does not model stops or targets: it checks entries only.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;

namespace NinjaTrader.Core
{
    public class GeneralOptionsType { public TimeZoneInfo TimeZoneInfo = TimeZoneInfo.Utc; }
    public static class Globals { public static GeneralOptionsType GeneralOptions = new GeneralOptionsType(); }
}
namespace NinjaTrader.Cbi
{
    public enum MarketPosition { Flat, Long, Short }
    public enum AccountItem { CashValue }
    public enum Currency { UsDollar }
    public class Position { public MarketPosition MarketPosition; }
    public class Account
    {
        public string Name = "Sim101"; public double Cash = 100000;
        public double Get(AccountItem i, Currency c) { return Cash; }
    }
    public class MasterInstrument
    {
        public string Name = "MNQ"; public double PointValue = 2;
        public double RoundToTickSize(double p) { return Math.Round(p / 0.25) * 0.25; }
    }
    public class Instrument { public MasterInstrument MasterInstrument = new MasterInstrument(); }
}
namespace NinjaTrader.Data
{
    public enum BarsPeriodType { Minute }
    public class BarsPeriod { public BarsPeriodType BarsPeriodType = BarsPeriodType.Minute; public int Value = 5; }
}
namespace NinjaTrader.NinjaScript
{
    public class NinjaScriptPropertyAttribute : Attribute { }
    public enum State { SetDefaults, DataLoaded, Historical, Realtime }
    public enum Calculate { OnBarClose }
    public enum EntryHandling { AllEntries }
    public enum StartBehavior { WaitUntilFlat }
    public enum CalculationMode { Price }
}
namespace NinjaTrader.NinjaScript.Strategies
{
    using NinjaTrader.Cbi;
    using NinjaTrader.Data;
    public class Series<T> { public List<T> L = new List<T>(); public T this[int ago] { get { return L[L.Count - 1 - ago]; } } }
    public abstract class Strategy
    {
        public State State; public string Name; public Calculate Calculate; public EntryHandling EntryHandling;
        public StartBehavior StartBehavior; public int EntriesPerDirection, ExitOnSessionCloseSeconds, BarsRequiredToTrade;
        public bool IsExitOnSessionCloseStrategy; public double Slippage;
        public BarsPeriod BarsPeriod = new BarsPeriod(); public Position Position = new Position();
        public Account Account = new Account(); public Instrument Instrument = new Instrument();
        public Series<DateTime> Time = new Series<DateTime>();
        public Series<double> Open = new Series<double>(), High = new Series<double>(), Low = new Series<double>(), Close = new Series<double>();
        public int CurrentBar { get { return Time.L.Count - 1; } }
        public double TickSize = 0.25;
        double stop, target;
        protected abstract void OnStateChange(); protected abstract void OnBarUpdate();
        public void Print(string s) { Console.Error.WriteLine(s); }
        public void SetStopLoss(CalculationMode m, double p) { stop = p; }
        public void SetProfitTarget(CalculationMode m, double p) { target = p; }
        void Go(MarketPosition m, int q)
        {
            Position.MarketPosition = m;
            Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "{0:yyyy-MM-dd HH:mm},{1},{2},{3},{4}",
                Time[0], m == MarketPosition.Long ? 1 : -1, q, stop, target));
        }
        public void EnterLong(int q) { Go(MarketPosition.Long, q); }
        public void EnterShort(int q) { Go(MarketPosition.Short, q); }
        public void ExitLong() { Position.MarketPosition = MarketPosition.Flat; }
        public void ExitShort() { Position.MarketPosition = MarketPosition.Flat; }
        public void Replay(string file, Action<Strategy> set, State run)
        {
            State = State.SetDefaults; OnStateChange(); set(this);
            State = State.DataLoaded; OnStateChange(); State = run;
            foreach (string line in File.ReadLines(file))
            {
                string[] f = line.Split(',');
                Time.L.Add(DateTime.ParseExact(f[0], "yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture));
                Open.L.Add(double.Parse(f[1], CultureInfo.InvariantCulture)); High.L.Add(double.Parse(f[2], CultureInfo.InvariantCulture));
                Low.L.Add(double.Parse(f[3], CultureInfo.InvariantCulture)); Close.L.Add(double.Parse(f[4], CultureInfo.InvariantCulture));
                OnBarUpdate();
            }
        }
    }
    public static class Check
    {
        // check.exe bars.csv maxRisk account instrument cash historical|realtime
        public static void Main(string[] a)
        {
            new OrbRetest15().Replay(a[0], s =>
            {
                ((OrbRetest15)s).MaxRiskDollars = double.Parse(a[1], CultureInfo.InvariantCulture);
                s.Account.Name = a[2]; s.Instrument.MasterInstrument.Name = a[3];
                s.Account.Cash = double.Parse(a[4], CultureInfo.InvariantCulture);
            }, a[5] == "realtime" ? State.Realtime : State.Historical);
        }
    }
}

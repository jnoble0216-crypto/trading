// 15-minute opening range breakout, retest, confirmation. Same rules as orb/strategy.py.
// Use on a 5-MINUTE chart of MNQ. Compiled and checked against orb/strategy.py with a stand-in
// for NinjaTrader (ninjatrader/check), but never run in NinjaTrader itself: test in sim first.
#region Using declarations
using System;
using System.ComponentModel.DataAnnotations;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public class OrbRetest15 : Strategy
    {
        private TimeZoneInfo eastern;
        private DateTime day;
        private double hi, lo, extreme;
        private int rangeBars, side;
        private bool touched, done;

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name = "OrbRetest15";
                Calculate = Calculate.OnBarClose;
                EntriesPerDirection = 1;
                EntryHandling = EntryHandling.AllEntries;
                IsExitOnSessionCloseStrategy = true;
                ExitOnSessionCloseSeconds = 1200;   // backup; normal flat time is 15:55 ET
                StartBehavior = StartBehavior.WaitUntilFlat;
                BarsRequiredToTrade = 3;
                Slippage = 1;

                AllowedInstrument = "MNQ";
                AllowedAccount = "Sim101";
                AccountFloor = 98000;
                MaxRiskDollars = 250;
                MaxContracts = 1;
                TargetR = 2;
                StopAtRetest = false;
            }
            else if (State == State.DataLoaded)
                eastern = TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");
        }

        protected override void OnBarUpdate()
        {
            if (BarsPeriod.BarsPeriodType != BarsPeriodType.Minute || BarsPeriod.Value != 5)
            {
                if (CurrentBar == 0) Print(Name + ": needs a 5-minute chart. Not trading.");
                return;
            }

            if (Instrument.MasterInstrument.Name != AllowedInstrument)
            {
                if (CurrentBar == 0) Print(Name + ": this chart is " + Instrument.MasterInstrument.Name
                    + ", allowed is " + AllowedInstrument + ". Not trading.");
                return;
            }

            // NinjaTrader stamps a bar with its END time, in the platform's time zone.
            DateTime et = TimeZoneInfo.ConvertTime(Time[0],
                NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo, eastern);
            int now = et.Hour * 100 + et.Minute;

            if (et.Date != day)
            {
                day = et.Date;
                hi = double.MinValue; lo = double.MaxValue;
                rangeBars = 0; side = 0; touched = false; done = false;
            }

            if (now >= 1555 && Position.MarketPosition != MarketPosition.Flat)
            {
                if (Position.MarketPosition == MarketPosition.Long) ExitLong(); else ExitShort();
                return;
            }

            if (now > 930 && now <= 945)
            {
                hi = Math.Max(hi, High[0]); lo = Math.Min(lo, Low[0]); rangeBars++;
                return;
            }
            if (now <= 945 || now > 1500 || rangeBars != 3 || done
                || CurrentBar < BarsRequiredToTrade || Position.MarketPosition != MarketPosition.Flat)
                return;

            int broke = Close[0] > hi ? 1 : Close[0] < lo ? -1 : 0;
            if (broke != 0 && broke != side) { side = broke; touched = false; return; }
            if (side == 0) return;

            double line = side == 1 ? hi : lo;
            double far = side == 1 ? Low[0] : High[0];
            if (!touched)
            {
                if (side * (far - line) > 0) return;    // line not touched yet
                touched = true; extreme = far;
            }
            extreme = side == 1 ? Math.Min(extreme, far) : Math.Max(extreme, far);

            if (side * (Close[0] - line) <= 0 || side * (Close[0] - Open[0]) <= 0) return;

            done = true;                                // one signal a day, taken or not
            Enter();
        }

        private void Enter()
        {
            double stop = StopAtRetest ? extreme - side * TickSize : (side == 1 ? lo : hi);
            double risk = side * (Close[0] - stop);
            double perContract = risk * Instrument.MasterInstrument.PointValue;
            int qty = (int)Math.Min(MaxContracts, Math.Floor(MaxRiskDollars / perContract));
            if (qty < 1)
            {
                Print(string.Format("{0} skipped: one contract risks ${1:F0}, limit ${2:F0}",
                    Time[0], perContract, MaxRiskDollars));
                return;
            }

            if (State == State.Realtime)
            {
                if (Account.Name != AllowedAccount)
                {
                    Print(Name + ": account is " + Account.Name + ", allowed is " + AllowedAccount + ". Not trading.");
                    return;
                }
                double cash = Account.Get(AccountItem.CashValue, Currency.UsDollar);
                if (cash - qty * perContract <= AccountFloor)
                {
                    Print(Name + ": a loss here would reach the account floor. Not trading.");
                    return;
                }
            }

            SetStopLoss(CalculationMode.Price, stop);
            // TargetR = 0 means no target, so push it out of reach.
            double r = TargetR > 0 ? TargetR : 100;
            SetProfitTarget(CalculationMode.Price,
                Instrument.MasterInstrument.RoundToTickSize(Close[0] + side * r * risk));
            if (side == 1) EnterLong(qty); else EnterShort(qty);
        }

        #region Properties
        [NinjaScriptProperty]
        [Display(Name = "Allowed instrument", Order = 0, GroupName = "Safety")]
        public string AllowedInstrument { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "Allowed account", Order = 1, GroupName = "Safety")]
        public string AllowedAccount { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "Account floor ($)", Order = 2, GroupName = "Safety")]
        public double AccountFloor { get; set; }

        [NinjaScriptProperty]
        [Range(1, double.MaxValue)]
        [Display(Name = "Max risk per trade ($)", Order = 3, GroupName = "Safety")]
        public double MaxRiskDollars { get; set; }

        [NinjaScriptProperty]
        [Range(1, 100)]
        [Display(Name = "Max contracts", Order = 4, GroupName = "Safety")]
        public int MaxContracts { get; set; }

        [NinjaScriptProperty]
        [Range(0, 100)]
        [Display(Name = "Target (x risk, 0 = none)", Order = 5, GroupName = "Strategy")]
        public double TargetR { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "Stop at retest instead of far side", Order = 6, GroupName = "Strategy")]
        public bool StopAtRetest { get; set; }
        #endregion
    }
}

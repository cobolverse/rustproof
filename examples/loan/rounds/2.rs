//! Prints how a loan is paid off, month by month.

use std::io;
use std::process::ExitCode;

type Cents = u64;

const LONGEST_LOAN: u32 = 600;
/// Total interest has seven digits before the decimal point; higher ones are lost.
const INTEREST_LIMIT: Cents = 1_000_000_000;

struct Loan {
    balance: Cents,
    /// Monthly interest rate in hundred-millionths.
    monthly_rate: u64,
    payment: Cents,
    total_interest: Cents,
    month: u32,
}

impl Loan {
    /// `yearly_rate` is in thousandths of a percent.
    fn new(principal: Cents, yearly_rate: u64, payment: Cents) -> Loan {
        Loan {
            balance: principal,
            monthly_rate: divide_rounded(yearly_rate * 1000, 12),
            payment,
            total_interest: 0,
            month: 0,
        }
    }

    fn interest(&self) -> Cents {
        divide_rounded(self.balance * self.monthly_rate, 100_000_000)
    }

    /// Pays one month and prints it if it belongs in the schedule.
    fn pay_month(&mut self) {
        self.month += 1;
        let interest = self.interest();
        self.total_interest = (self.total_interest + interest) % INTEREST_LIMIT;
        // The last payment is only what is still owed.
        self.payment = self.payment.min(self.balance + interest);
        self.balance -= self.payment - interest;

        if self.month <= 12 || self.month % 12 == 1 || self.balance == 0 {
            println!(
                "{:>3}{:>9}{:>9}{:>12}",
                self.month,
                money(self.payment),
                money(interest),
                money(self.balance)
            );
        }
    }
}

fn divide_rounded(amount: u64, by: u64) -> u64 {
    (amount + by / 2) / by
}

/// `1,234.50`, with thousands separators.
fn money(amount: Cents) -> String {
    let (whole, cents) = (amount / 100, amount % 100);
    match (whole / 1_000_000, whole / 1000 % 1000, whole % 1000) {
        (0, 0, units) => format!("{units}.{cents:02}"),
        (0, thousands, units) => format!("{thousands},{units:03}.{cents:02}"),
        (millions, thousands, units) => format!("{millions},{thousands:03},{units:03}.{cents:02}"),
    }
}

/// Asks for a number and returns it scaled by 10^`decimals`. Like the original, it reads
/// no more characters than the field has digits, so `99.999` for a rate is 99.99. Then only
/// the last `digits` before the decimal point are kept.
fn ask(question: &str, digits: usize, decimals: usize) -> io::Result<u64> {
    println!("{question}");
    let mut answer = String::new();
    io::stdin().read_line(&mut answer)?;
    let answer = answer.trim_end();
    let read = answer.get(..digits + decimals).unwrap_or(answer);
    let (whole, fraction) = read.split_once('.').unwrap_or((read, ""));
    let kept = &whole[whole.len().saturating_sub(digits)..];
    Ok(format!("{kept}{fraction:0<decimals$.decimals$}").parse().unwrap_or(0))
}

fn main() -> io::Result<ExitCode> {
    let principal = ask("PRINCIPAL?", 6, 2)?;
    let yearly_rate = ask("YEARLY RATE, PERCENT?", 2, 3)?;
    let payment = ask("MONTHLY PAYMENT?", 5, 2)?;
    if principal == 0 || payment == 0 {
        println!("NOTHING TO DO");
        return Ok(ExitCode::from(2));
    }

    let mut loan = Loan::new(principal, yearly_rate, payment);
    if payment <= loan.interest() {
        println!("THE PAYMENT NEVER COVERS THE INTEREST");
        return Ok(ExitCode::from(1));
    }
    while loan.balance > 0 && loan.month < LONGEST_LOAN {
        loan.pay_month();
    }

    if loan.balance > 0 {
        println!("NOT PAID OFF AFTER 50 YEARS");
    } else {
        println!("PAID OFF IN {:>2} YEARS {:>2} MONTHS", loan.month / 12, loan.month % 12);
    }
    println!("INTEREST PAID {:>12}", money(loan.total_interest));
    Ok(ExitCode::SUCCESS)
}

//! Weekly pay register: reads `employee.dat`, prints a line per employee and totals.

use std::fs;
use std::process::ExitCode;

/// Money is held in whole cents, hours in tenths of an hour.
type Cents = u64;
type Tenths = u64;

const FULL_WEEK: Tenths = 400;
/// Gross pay has six digits before the decimal point; anything above is lost.
const GROSS_LIMIT: Cents = 100_000_000;

enum PayType {
    Hourly,
    Salaried,
}

struct Employee {
    id: String,
    name: String,
    type_code: char,
    hours: Tenths,
    rate: Cents,
}

struct Pay {
    overtime: Tenths,
    gross: Cents,
    tax: Cents,
    net: Cents,
}

#[derive(Default)]
struct Totals {
    paid: u32,
    rejected: u32,
    gross: Cents,
    net: Cents,
}

impl Employee {
    /// Splits a fixed-width record; short lines count as padded with spaces.
    fn parse(line: &str) -> Employee {
        let record = format!("{line:<35}");
        Employee {
            id: record[0..5].to_string(),
            name: record[5..25].to_string(),
            type_code: record.as_bytes()[25] as char,
            hours: number(&record[26..30]),
            rate: number(&record[30..35]),
        }
    }

    fn pay_type(&self) -> Option<PayType> {
        match self.type_code {
            'H' => Some(PayType::Hourly),
            'S' => Some(PayType::Salaried),
            _ => None,
        }
    }
}

impl Pay {
    fn compute(pay_type: PayType, hours: Tenths, rate: Cents) -> Pay {
        let (regular, overtime) = match pay_type {
            PayType::Salaried => (FULL_WEEK, 0),
            PayType::Hourly => (hours.min(FULL_WEEK), hours.saturating_sub(FULL_WEEK)),
        };
        // Tenths of hours times cents, with overtime at 1.5: hundredths of a cent.
        let gross = round_hundredths(regular * rate * 10 + overtime * rate * 15) % GROSS_LIMIT;
        let tax = weekly_tax(gross);
        Pay { overtime, gross, tax, net: gross - tax }
    }
}

/// Nothing up to $200, 15% up to $1,000, 28% above that.
fn weekly_tax(gross: Cents) -> Cents {
    match gross {
        0..=20_000 => 0,
        20_001..=100_000 => round_hundredths((gross - 20_000) * 15),
        _ => 12_000 + round_hundredths((gross - 100_000) * 28),
    }
}

/// Rounds hundredths of a cent to cents, halves up.
fn round_hundredths(amount: u64) -> Cents {
    (amount + 50) / 100
}

fn number(digits: &str) -> u64 {
    digits.parse().unwrap_or(0)
}

/// Dollars and cents with thousands separators, such as `$1,234.50`.
fn dollars(amount: Cents) -> String {
    let whole = (amount / 100).to_string();
    let mut text = String::from("$");
    for (i, digit) in whole.chars().enumerate() {
        if i > 0 && (whole.len() - i).is_multiple_of(3) {
            text.push(',');
        }
        text.push(digit);
    }
    format!("{text}.{:02}", amount % 100)
}

fn print_pay(employee: &Employee, pay: &Pay) {
    println!(
        "{:>5} {}{:>5} {:>11}{:>11}{:>11}",
        number(&employee.id),
        employee.name,
        format!("{}.{}", pay.overtime / 10, pay.overtime % 10),
        dollars(pay.gross),
        dollars(pay.tax),
        dollars(pay.net),
    );
}

fn main() -> ExitCode {
    let Ok(file) = fs::read_to_string("employee.dat") else {
        eprintln!("cannot read employee.dat");
        return ExitCode::FAILURE;
    };
    println!("   ID NAME                   OT      GROSS        TAX        NET");

    let mut totals = Totals::default();
    for employee in file.lines().map(Employee::parse) {
        let Some(pay_type) = employee.pay_type() else {
            println!("BAD TYPE {} FOR {}", employee.type_code, employee.id);
            totals.rejected += 1;
            continue;
        };
        let pay = Pay::compute(pay_type, employee.hours, employee.rate);
        print_pay(&employee, &pay);
        totals.paid += 1;
        totals.gross += pay.gross;
        totals.net += pay.net;
    }

    println!("TOTAL     {:>4}{:>14}{:>14}", totals.paid, dollars(totals.gross), dollars(totals.net));
    if totals.rejected > 0 { ExitCode::from(4) } else { ExitCode::SUCCESS }
}

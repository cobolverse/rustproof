use std::io::{self, BufRead, Write};

/// All money is held in cents; the rate is held in thousandths of a percent.
const MAX_MONTHS: u32 = 600;
/// PIC 9(5)V99 holds at most 99999.99, so values wrap modulo this many cents.
const INTEREST_MODULUS: i64 = 10_000_000;
/// PIC 9(7)V99 for the running interest total.
const TOTAL_MODULUS: i64 = 1_000_000_000;
/// PIC V9(8): the monthly rate is held in units of 1e-8.
const RATE_SCALE: i64 = 100_000_000;

struct LoanTerms {
    principal: i64,
    yearly_rate: i64,
    payment: i64,
}

/// Emulates ACCEPT into an unsigned numeric item: keep only as many
/// characters as the item has digits (a typed '.' counts), then align the
/// digits on the decimal point, dropping extra high-order and low-order digits.
fn accept_number(line: &str, int_digits: usize, scale: usize) -> i64 {
    let typed: String = line.chars().take(int_digits + scale).collect();
    let mut int_part = String::new();
    let mut frac_part = String::new();
    let mut seen_point = false;
    for c in typed.chars() {
        match c {
            '.' => seen_point = true,
            d if d.is_ascii_digit() => {
                if seen_point {
                    frac_part.push(d);
                } else {
                    int_part.push(d);
                }
            }
            _ => {}
        }
    }
    let keep_from = int_part.len().saturating_sub(int_digits);
    let mut digits = int_part[keep_from..].to_string();
    frac_part.truncate(scale);
    while frac_part.len() < scale {
        frac_part.push('0');
    }
    digits.push_str(&frac_part);
    digits.parse().unwrap_or(0)
}

fn prompt(out: &mut impl Write, input: &mut impl BufRead, text: &str, int_digits: usize, scale: usize) -> i64 {
    let _ = writeln!(out, "{text}");
    let mut line = String::new();
    let _ = input.read_line(&mut line);
    let line = line.trim_end_matches(['\n', '\r']);
    accept_number(line, int_digits, scale)
}

/// Monthly rate in 1e-8 units: yearly percent / 1200, rounded half up.
fn monthly_rate(yearly_rate: i64) -> i64 {
    // (rate / 1000) / 1200 * 1e8 = rate * 250 / 3, rounded half up
    (yearly_rate * 500 + 3) / 6
}

/// Interest for one month in cents, rounded, wrapped to the item's size.
fn interest_on(balance: i64, rate: i64) -> i64 {
    let rounded = (balance * rate * 2 + RATE_SCALE) / (2 * RATE_SCALE);
    rounded % INTEREST_MODULUS
}

/// Edited picture with `int_positions` digit places, zero-suppressed with
/// commas every three digits, and two decimals (e.g. ZZ,ZZ9.99).
fn edit_amount(cents: i64, int_positions: usize) -> String {
    let modulus = 10_i64.pow(int_positions as u32);
    let whole = (cents / 100) % modulus;
    let digits = format!("{:0width$}", whole, width = int_positions);
    let first_shown = digits
        .bytes()
        .position(|b| b != b'0')
        .unwrap_or(int_positions - 1);
    let mut out = String::new();
    for (i, ch) in digits.chars().enumerate() {
        if i > 0 && (int_positions - i).is_multiple_of(3) {
            out.push(if first_shown < i { ',' } else { ' ' });
        }
        out.push(if i < first_shown { ' ' } else { ch });
    }
    out.push_str(&format!(".{:02}", cents % 100));
    out
}

struct Loan {
    balance: i64,
    rate: i64,
    payment: i64,
    total_interest: i64,
    month: u32,
}

impl Loan {
    /// Runs one month and returns the report line if one is due.
    fn pay_one_month(&mut self) -> Option<String> {
        self.month += 1;
        let interest = interest_on(self.balance, self.rate);
        self.total_interest = (self.total_interest + interest) % TOTAL_MODULUS;
        let principal_part = self.payment - interest;
        if principal_part > self.balance {
            // Final, smaller payment.
            self.payment = (self.balance + interest) % INTEREST_MODULUS;
            self.balance = 0;
        } else {
            self.balance -= principal_part;
        }
        if self.month < 13 || self.month % 12 == 1 || self.balance == 0 {
            Some(format!(
                "{:>3}{}{}{}",
                self.month,
                edit_amount(self.payment, 5),
                edit_amount(interest, 5),
                edit_amount(self.balance, 7)
            ))
        } else {
            None
        }
    }
}

fn finish(out: &mut impl Write, code: i32) -> ! {
    let _ = out.flush();
    std::process::exit(code);
}

fn main() {
    let stdin = io::stdin();
    let mut input = stdin.lock();
    let stdout = io::stdout();
    let mut out = stdout.lock();

    let terms = LoanTerms {
        principal: prompt(&mut out, &mut input, "PRINCIPAL?", 6, 2),
        yearly_rate: prompt(&mut out, &mut input, "YEARLY RATE, PERCENT?", 2, 3),
        payment: prompt(&mut out, &mut input, "MONTHLY PAYMENT?", 5, 2),
    };
    if terms.principal == 0 || terms.payment == 0 {
        let _ = writeln!(out, "NOTHING TO DO");
        finish(&mut out, 2);
    }

    let rate = monthly_rate(terms.yearly_rate);
    if terms.payment <= interest_on(terms.principal, rate) {
        let _ = writeln!(out, "THE PAYMENT NEVER COVERS THE INTEREST");
        finish(&mut out, 1);
    }

    let mut loan = Loan {
        balance: terms.principal,
        rate,
        payment: terms.payment,
        total_interest: 0,
        month: 0,
    };
    while loan.balance != 0 && loan.month != MAX_MONTHS {
        if let Some(line) = loan.pay_one_month() {
            let _ = writeln!(out, "{line}");
        }
    }

    if loan.balance > 0 {
        let _ = writeln!(out, "NOT PAID OFF AFTER 50 YEARS");
    } else {
        let _ = writeln!(
            out,
            "PAID OFF IN {:>2} YEARS {:>2} MONTHS",
            loan.month / 12,
            loan.month % 12
        );
    }
    let _ = writeln!(out, "INTEREST PAID {}", edit_amount(loan.total_interest, 7));
    finish(&mut out, 0);
}

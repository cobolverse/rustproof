//! Account statements from `trans.dat`, with a fee and a list for overdrawn accounts.

use std::fs;
use std::io::{self, Write};
use std::process::ExitCode;

/// Money in whole cents; negative is owed to the bank.
type Cents = i64;

/// Balances have six digits before the decimal point.
const BALANCE_LIMIT: Cents = 100_000_000;
const SMALLEST_FEE: Cents = 250;
const LARGEST_FEE: Cents = 99_999;

enum Kind {
    Money,
    Note,
    Unknown,
}

struct Transaction {
    account: String,
    kind: Kind,
    amount: Cents,
    memo: String,
}

#[derive(Default)]
struct Summary {
    accounts: u32,
    rejects: u32,
    total: Cents,
}

impl Transaction {
    fn parse(line: &str) -> Transaction {
        let record = format!("{line:<26}");
        Transaction {
            account: record[0..6].to_string(),
            kind: match &record[6..7] {
                "D" | "W" | "I" => Kind::Money,
                "N" => Kind::Note,
                _ => Kind::Unknown,
            },
            amount: signed_number(&record[7..14]),
            memo: record[14..26].to_string(),
        }
    }
}

/// Reads digits whose last one carries the sign: `p` to `y` are negative 0 to 9.
fn signed_number(text: &str) -> Cents {
    let mut value = 0;
    let mut negative = false;
    for byte in text.bytes() {
        let digit = match byte {
            b'0'..=b'9' => byte - b'0',
            b'p'..=b'y' => {
                negative = true;
                byte - b'p'
            }
            _ => 0,
        };
        value = value * 10 + Cents::from(digit);
    }
    if negative { -value } else { value }
}

/// An amount without its sign, with thousands separators: `1,234.50`.
fn grouped(amount: Cents) -> String {
    let cents = amount.unsigned_abs();
    let (thousands, units) = (cents / 100_000, cents / 100 % 1000);
    if thousands > 0 {
        format!("{thousands},{units:03}.{:02}", cents % 100)
    } else {
        format!("{units}.{:02}", cents % 100)
    }
}

/// A balance as the statement shows it, `CR` marking a negative one.
fn balance_text(balance: Cents) -> String {
    let shown = balance % BALANCE_LIMIT;
    format!("{:>10}{}", grouped(shown), if shown < 0 { "CR" } else { "  " })
}

/// 1.5% of the overdraft, rounded, within the limits.
fn overdraft_fee(balance: Cents) -> Cents {
    let fee = (-balance * 15 + 500) / 1000;
    fee.clamp(SMALLEST_FEE, LARGEST_FEE)
}

/// Prints one account's transactions and returns its balance, or None if no money moved.
fn print_account(transactions: &[Transaction], summary: &mut Summary) -> Option<Cents> {
    let account = &transactions[0].account;
    let mut balance = 0;
    let mut lines = 0;
    for transaction in transactions {
        match transaction.kind {
            Kind::Note => println!("{account} NOTE {}", transaction.memo),
            Kind::Unknown => summary.rejects += 1,
            Kind::Money if (balance + transaction.amount).abs() >= BALANCE_LIMIT => {
                println!("{account} BALANCE TOO LARGE");
                summary.rejects += 1;
            }
            Kind::Money => {
                balance += transaction.amount;
                lines += 1;
                println!(
                    "{:<6} {}{:>10}{}{}",
                    if lines == 1 { account.as_str() } else { "" },
                    transaction.memo,
                    grouped(transaction.amount),
                    if transaction.amount < 0 { "-" } else { " " },
                    balance_text(balance),
                );
            }
        }
    }
    (lines > 0).then_some(balance)
}

/// Charges the fee, lists the account in the overdrawn file and returns the new balance.
fn charge_overdraft(account: &str, balance: Cents, list: &mut impl Write) -> io::Result<Cents> {
    let fee = overdraft_fee(balance);
    let fee_text = format!("{:>3}.{:02}", fee / 100, fee % 100);
    let owed = format!("-{}.{:02}", -balance / 100, -balance % 100);
    writeln!(list, "{account} {owed:>10} {fee_text}")?;
    println!("{account} OVERDRAWN, FEE {fee_text}");
    Ok((balance - fee) % BALANCE_LIMIT)
}

fn main() -> io::Result<ExitCode> {
    let Ok(file) = fs::read_to_string("trans.dat") else {
        println!("NO TRANSACTIONS, STATUS 35");
        return Ok(ExitCode::from(8));
    };
    let transactions: Vec<Transaction> = file.lines().map(Transaction::parse).collect();
    let mut overdrawn = fs::File::create("overdrawn.txt")?;

    let mut summary = Summary::default();
    for group in transactions.chunk_by(|a, b| a.account == b.account) {
        let Some(mut balance) = print_account(group, &mut summary) else { continue };
        summary.accounts += 1;
        if balance < 0 {
            balance = charge_overdraft(&group[0].account, balance, &mut overdrawn)?;
        }
        summary.total += balance;
    }

    println!("ACCOUNTS {:04} REJECTS {:04}", summary.accounts, summary.rejects);
    println!("GRAND TOTAL {}", balance_text(summary.total));
    Ok(ExitCode::SUCCESS)
}

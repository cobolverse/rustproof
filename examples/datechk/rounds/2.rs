//! Checks dates typed as YYYYMMDD and names the weekday. `00000000` ends the run.

use std::io;

const WEEKDAYS: [&str; 7] =
    ["SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY"];
const DAYS_IN_MONTH: [u32; 12] = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
const LAST_ENTRY: &str = "00000000";

struct Date {
    year: u32,
    month: u32,
    day: u32,
}

impl Date {
    /// A real date from 1601 on, or what is wrong with the text.
    fn parse(text: &str) -> Result<Date, String> {
        if !text.bytes().all(|b| b.is_ascii_digit()) {
            return Err("NOT NUMERIC".to_string());
        }
        let number = |digits: &str| digits.parse::<u32>().unwrap_or(0);
        let date = Date {
            year: number(&text[0..4]),
            month: number(&text[4..6]),
            day: number(&text[6..8]),
        };
        if date.year < 1601 {
            Err("BEFORE 1601".to_string())
        } else if !(1..=12).contains(&date.month) {
            Err(format!("NO MONTH {:02}", date.month))
        } else if date.day < 1 || date.day > date.days_in_month() {
            Err(format!("NO DAY {:02}", date.day))
        } else {
            Ok(date)
        }
    }

    fn is_leap_year(&self) -> bool {
        self.year.is_multiple_of(4)
            && (!self.year.is_multiple_of(100) || self.year.is_multiple_of(400))
    }

    fn days_in_month(&self) -> u32 {
        let leap_day = self.month == 2 && self.is_leap_year();
        DAYS_IN_MONTH[self.month as usize - 1] + u32::from(leap_day)
    }

    fn day_of_year(&self) -> u32 {
        let earlier_months: u32 = DAYS_IN_MONTH[..self.month as usize - 1].iter().sum();
        let leap_day = self.month > 2 && self.is_leap_year();
        earlier_months + self.day + u32::from(leap_day)
    }

    fn weekday(&self) -> &'static str {
        let past = self.year - 1;
        let days = past * 365 + past / 4 - past / 100 + past / 400 + self.day_of_year();
        WEEKDAYS[days as usize % 7]
    }
}

fn main() -> io::Result<()> {
    let mut good = 0;
    let mut bad = 0;
    for line in io::stdin().lines() {
        // An entry is always eight characters wide.
        let entry = format!("{:<8.8}", line?);
        if entry == LAST_ENTRY {
            break;
        }
        match Date::parse(&entry) {
            Ok(date) => {
                println!("{entry} {:<9} DAY {:03}", date.weekday(), date.day_of_year());
                good += 1;
            }
            Err(problem) => {
                println!("{entry} {problem}");
                bad += 1;
            }
        }
    }
    println!("GOOD {good:04} BAD {bad:04}");
    Ok(())
}

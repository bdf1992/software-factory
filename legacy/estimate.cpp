// estimate.cpp -- legacy print-estimating kernel.
//
// A small, self-contained stand-in for a long-lived desktop estimator, written
// for this showcase. It is deliberately "legacy": doubles for money, a float
// for one rate, integer truncation, and an order of operations that customers
// have priced against for years. The factory's job is to move this behavior to
// .NET without changing a single cent unless a person approves the change.
//
// Input (stdin), one job per line:
//   id=J1;qty=500;fw=3.5;fh=2;sw=19;sh=13;stock=42.5;cf=4;cb=0;bleed=0.125;
//   mr=15;rate=85.3;sph=6000;spoil=3;markup=40;rush=0;cuts=4
// Output (stdout), one line per job:
//   id|up|sheets|paper|press|ink|finishing|subtotal|total
// or id|ERROR|<reason>

#include <cmath>
#include <cstdio>
#include <iostream>
#include <map>
#include <sstream>
#include <string>

static const double INK_PER_SHEET_PER_PLATE = 0.0035;
static const double CUT_COST_PER_LIFT = 0.75;
static const int SHEETS_PER_LIFT = 500;
static const int MAKEREADY_SHEETS_PER_PLATE = 10;
static const double MINIMUM_CHARGE = 35.00;
static const double RUSH_FACTOR = 1.25;

struct Job {
    std::string id;
    int qty = 0;
    double fw = 0, fh = 0, sw = 0, sh = 0, bleed = 0;
    double stock = 0;          // cost per 1,000 sheets
    int cf = 0, cb = 0;        // colors front / back
    int mr = 0;                // makeready minutes per plate
    float rate = 0;            // press rate per hour (stored as float since v2)
    int sph = 0;               // sheets per hour
    int spoil = 0;             // spoilage percent (whole number)
    double markup = 0;         // percent
    int rush = 0;
    int cuts = 0;
};

// unit:money -- cents, half away from zero
static double money(double v) { return std::round(v * 100.0) / 100.0; }

// unit:imposition -- best of straight and rotated layouts
static int imposition(const Job& j) {
    double w = j.fw + 2 * j.bleed, h = j.fh + 2 * j.bleed;
    int straight = (int)(j.sw / w) * (int)(j.sh / h);
    int rotated = (int)(j.sw / h) * (int)(j.sh / w);
    return straight > rotated ? straight : rotated;
}

// unit:sheets -- run + makeready + spoilage (integer percent, truncates)
static int sheets(const Job& j, int up) {
    int run = (int)std::ceil(j.qty / (double)up);
    int plates = j.cf + j.cb;
    int makeready = MAKEREADY_SHEETS_PER_PLATE * plates;
    int spoilage = run * j.spoil / 100;
    return run + makeready + spoilage;
}

// unit:paper
static double paper(const Job& j, int total) { return money(total * j.stock / 1000.0); }

// unit:press -- makeready time per plate plus run time; two passes if backed
static double press(const Job& j, int total) {
    int plates = j.cf + j.cb;
    double hours = j.mr * plates / 60.0 + total / (double)j.sph * (j.cb > 0 ? 2 : 1);
    return money(hours * j.rate);
}

// unit:ink
static double ink(const Job& j, int total) {
    return money(total * (j.cf + j.cb) * INK_PER_SHEET_PER_PLATE);
}

// unit:finishing -- each cut is made once per lift
static double finishing(const Job& j, int total) {
    int lifts = (int)std::ceil(total / (double)SHEETS_PER_LIFT);
    return money(j.cuts * CUT_COST_PER_LIFT * lifts);
}

// unit:total -- markup, then minimum charge, then rush (order is load-bearing)
static double total_price(const Job& j, double subtotal) {
    double t = money(subtotal * (1.0 + j.markup / 100.0));
    if (t < MINIMUM_CHARGE) t = MINIMUM_CHARGE;
    if (j.rush) t = money(t * RUSH_FACTOR);
    return t;
}

static bool parse(const std::string& line, Job& j, std::string& err) {
    std::map<std::string, std::string> kv;
    std::stringstream ss(line);
    std::string part;
    while (std::getline(ss, part, ';')) {
        size_t eq = part.find('=');
        if (eq == std::string::npos) continue;
        kv[part.substr(0, eq)] = part.substr(eq + 1);
    }
    const char* req[] = {"id", "qty", "fw", "fh", "sw", "sh", "stock", "cf", "cb", "bleed",
                         "mr", "rate", "sph", "spoil", "markup", "rush", "cuts"};
    for (const char* k : req)
        if (!kv.count(k)) { err = std::string("missing_") + k; j.id = kv.count("id") ? kv["id"] : "?"; return false; }
    j.id = kv["id"];
    j.qty = std::stoi(kv["qty"]);
    j.fw = std::stod(kv["fw"]); j.fh = std::stod(kv["fh"]);
    j.sw = std::stod(kv["sw"]); j.sh = std::stod(kv["sh"]);
    j.stock = std::stod(kv["stock"]);
    j.cf = std::stoi(kv["cf"]); j.cb = std::stoi(kv["cb"]);
    j.bleed = std::stod(kv["bleed"]);
    j.mr = std::stoi(kv["mr"]);
    j.rate = std::stof(kv["rate"]);
    j.sph = std::stoi(kv["sph"]);
    j.spoil = std::stoi(kv["spoil"]);
    j.markup = std::stod(kv["markup"]);
    j.rush = std::stoi(kv["rush"]);
    j.cuts = std::stoi(kv["cuts"]);
    if (j.qty <= 0 || j.sph <= 0 || j.cf + j.cb <= 0) { err = "invalid_job"; return false; }
    return true;
}

int main() {
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.empty()) continue;
        Job j;
        std::string err;
        bool ok = false;
        try { ok = parse(line, j, err); } catch (...) { err = "malformed"; }
        if (!ok) { std::printf("%s|ERROR|%s\n", j.id.c_str(), err.c_str()); continue; }
        int up = imposition(j);
        if (up < 1) { std::printf("%s|ERROR|does_not_fit\n", j.id.c_str()); continue; }
        int total = sheets(j, up);
        double p = paper(j, total), pr = press(j, total), in = ink(j, total), f = finishing(j, total);
        double sub = money(p + pr + in + f);
        double t = total_price(j, sub);
        std::printf("%s|%d|%d|%.2f|%.2f|%.2f|%.2f|%.2f|%.2f\n", j.id.c_str(), up, total, p, pr, in, f, sub, t);
    }
    return 0;
}

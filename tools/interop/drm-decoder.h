// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <QObject>
#include <QString>

// Only the signal destinations used by the independent audio processor.
class drmDecoder : public QObject {
    Q_OBJECT
public:
    int good = 0, bad = 0;
public slots:
    void aacData(QString) {}
    void faadSuccess(bool ok) { if (ok) ++good; else ++bad; }
    void samplesAvailable() {}
};

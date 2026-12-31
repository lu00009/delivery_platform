package com.adamago.customer

import android.app.Activity
import android.content.Intent
import android.os.Bundle

/**
 * Brings the running app back to the front after a payment and closes the
 * browser tab above it. Nothing in the link is read: the payment screen asks
 * the API for the status when the app resumes.
 */
class PaymentReturnActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        startActivity(
            Intent(this, MainActivity::class.java).addFlags(
                Intent.FLAG_ACTIVITY_NEW_TASK or
                    Intent.FLAG_ACTIVITY_CLEAR_TOP or
                    Intent.FLAG_ACTIVITY_SINGLE_TOP,
            ),
        )
        finish()
    }
}

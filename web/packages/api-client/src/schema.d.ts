// GENERATED FILE. DO NOT EDIT.
// Source: web/packages/api-client/openapi.json (from backend: python -m app.openapi_export)
// Regenerate: pnpm gen:api (in web/)

export interface paths {
    "/api/v1/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Health
         * @description Liveness: the process is up and serving. Checks no dependencies.
         */
        get: operations["health_api_v1_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Ready
         * @description Readiness: the database answers SELECT 1 and Redis answers PING.
         */
        get: operations["ready_api_v1_ready_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/otp/request": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Request Otp
         * @description Send a 6-digit login code by SMS.
         *
         *     The SMS is in the account's preferred language; for a phone without an
         *     account, in the ``Accept-Language`` (``am``, ``om``, ``en``), else English.
         *
         *     Answers 200 whether or not the phone has an account. Limits: one request
         *     per phone per 60 s, 5 per phone per hour, 20 per IP per hour (429
         *     ``RATE_LIMITED`` with ``details.retry_after``).
         */
        post: operations["request_otp_api_v1_auth_otp_request_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/otp/verify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Verify Otp
         * @description Exchange a login code for tokens; creates the user (with ``role_hint``) if new.
         *
         *     A code is single use, lives 5 minutes, and is invalidated after 5 wrong attempts.
         */
        post: operations["verify_otp_api_v1_auth_otp_verify_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/google": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Google Login
         * @description Exchange a Google ID token for tokens; creates the user (with ``role_hint``) if new.
         *
         *     The token is verified on the server (signature, expiry, issuer, audience).
         *     A new user has ``phone_verified: false`` and gets 403 ``PHONE_REQUIRED``
         *     on checkout and courier/merchant submission until they verify a phone
         *     with ``/me/phone/otp/*``.
         */
        post: operations["google_login_api_v1_auth_google_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Refresh
         * @description Rotate a refresh token. Reusing a rotated token ends the whole session family.
         *
         *     Exception: within ``REFRESH_REUSE_GRACE_SECONDS`` (default 20) of its
         *     rotation, a token whose replacement is still unused returns that same
         *     replacement pair, so two refreshes sent at once both succeed.
         */
        post: operations["refresh_api_v1_auth_refresh_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Logout
         * @description Revoke the given refresh token of the signed-in user.
         */
        post: operations["logout_api_v1_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/admin/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Admin Login
         * @description Admin email + password login. Locked for 15 minutes after 10 failed attempts.
         */
        post: operations["admin_login_api_v1_auth_admin_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me/phone/otp/request": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Request Phone Otp
         * @description Send a code to the phone to add to this account (same limits as ``/auth/otp/request``).
         *
         *     The SMS is in the user's preferred language.
         *
         *     409 ``PHONE_ALREADY_VERIFIED`` if the account already has a phone.
         */
        post: operations["request_phone_otp_api_v1_me_phone_otp_request_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me/phone/otp/verify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Verify Phone Otp
         * @description Attach the phone after checking its code.
         *
         *     409 ``PHONE_IN_USE`` if another account has this phone: accounts are never
         *     merged automatically.
         */
        post: operations["verify_phone_otp_api_v1_me_phone_otp_verify_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me/identities/google": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Link Google
         * @description Link a Google account so it can be used to sign in.
         *
         *     409 ``GOOGLE_ACCOUNT_IN_USE`` if it is linked to another account,
         *     409 ``GOOGLE_ALREADY_LINKED`` if this account has a different one.
         */
        post: operations["link_google_api_v1_me_identities_google_post"];
        /**
         * Unlink Google
         * @description Unlink Google. 409 ``LAST_LOGIN_METHOD`` if the account has no verified phone.
         */
        delete: operations["unlink_google_api_v1_me_identities_google_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Profile
         * @description The signed-in user's profile.
         */
        get: operations["get_profile_api_v1_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Update Profile
         * @description Change ``full_name``, ``email`` and ``preferred_language``; only the fields sent change.
         *
         *     The phone cannot be changed here (a ``phone`` field is a 422). 409
         *     ``EMAIL_IN_USE`` if another account has the email (compared ignoring case);
         *     403 ``ADMIN_EMAIL_CHANGE_NOT_ALLOWED`` for an admin's email.
         */
        patch: operations["update_profile_api_v1_me_patch"];
        trace?: never;
    };
    "/api/v1/me/addresses": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Addresses
         * @description The signed-in customer's saved addresses.
         */
        get: operations["list_addresses_api_v1_me_addresses_get"];
        put?: never;
        /**
         * Create Address
         * @description Save an address. At most 10 per customer (409 ``ADDRESS_LIMIT_REACHED``).
         *
         *     The point must be in Ethiopia: latitude 3..15, longitude 33..48, else 422
         *     ``OUT_OF_RANGE`` with ``details.field``.
         */
        post: operations["create_address_api_v1_me_addresses_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me/addresses/{address_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Address
         * @description One of the customer's addresses; 404 ``ADDRESS_NOT_FOUND`` for anyone else's.
         */
        get: operations["get_address_api_v1_me_addresses__address_id__get"];
        put?: never;
        post?: never;
        /**
         * Delete Address
         * @description Delete an address. Deleting the default leaves no default.
         */
        delete: operations["delete_address_api_v1_me_addresses__address_id__delete"];
        options?: never;
        head?: never;
        /**
         * Update Address
         * @description Change an address; only the fields sent change. ``is_default: true`` moves the default.
         */
        patch: operations["update_address_api_v1_me_addresses__address_id__patch"];
        trace?: never;
    };
    "/api/v1/devices": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Register Device
         * @description Register this install's FCM push token; call after sign-in and whenever it changes.
         *
         *     Upserts by token, so repeating the call is safe, and a token last used by
         *     another account moves to this one. ``app`` must be the caller's app
         *     (customer, courier or merchant), else 403 ``APP_ROLE_MISMATCH``.
         */
        post: operations["register_device_api_v1_devices_post"];
        /**
         * Unregister Device
         * @description Stop pushes to this install; call on logout, before ``/auth/logout``.
         *
         *     Always 204: a token that is unknown or belongs to another account is left alone.
         */
        delete: operations["unregister_device_api_v1_devices_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/notifications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Notifications
         * @description The caller's notifications, newest first: what was pushed, in the language it was sent.
         *
         *     A notification is listed even if the push did not reach a device
         *     (``pushed`` false). Opening one should load the order with
         *     ``GET /orders/{order_id}`` (or the courier's offer), never trust ``data``
         *     alone.
         */
        get: operations["list_notifications_api_v1_notifications_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/realtime/ticket": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Issue Ticket
         * @description A single-use ticket to open ``/ws?ticket=...`` within 30 s.
         *
         *     For browsers, whose access token lives in an httpOnly cookie the page
         *     cannot read: the web server calls this with the token and passes only the
         *     ticket to the page.
         */
        post: operations["issue_ticket_api_v1_realtime_ticket_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/uploads/presign": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Presign Upload
         * @description Get a presigned PUT URL (valid 5 minutes) for one file.
         *
         *     Who may upload what: ``merchant_doc`` and ``merchant_logo`` merchant owners,
         *     ``product_image`` merchant owners and staff, ``courier_doc`` couriers;
         *     anyone else gets 403. Types: image/jpeg, image/png, image/webp (max 5 MB),
         *     and application/pdf (max 10 MB) for documents only. With ``thumbnail_size``
         *     the answer also has a URL for a small copy, which lists then show. 422
         *     ``UNSUPPORTED_FILE_TYPE`` / ``FILE_TOO_LARGE`` otherwise.
         */
        post: operations["presign_upload_api_v1_uploads_presign_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/uploads/confirm": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Confirm Upload
         * @description Confirm an upload after the PUT, so it can be attached.
         *
         *     409 ``UPLOAD_NOT_RECEIVED`` if the file is not in storage yet; 422
         *     ``UPLOAD_MISMATCH`` (and the file is deleted) if its size or type differs
         *     from what was declared; 404 ``UPLOAD_NOT_FOUND`` for another user's key.
         */
        post: operations["confirm_upload_api_v1_uploads_confirm_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/uploads/relay/{token}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Relay Upload
         * @description The upload URL from ``/presign`` when files are stored in Cloudinary.
         *
         *     PUT the file body with the ``Content-Type`` from ``/presign``; no sign-in,
         *     the URL itself is the permission (signed, valid 5 minutes). 403
         *     ``UPLOAD_URL_INVALID`` for a changed or expired URL; 422 ``UPLOAD_MISMATCH``
         *     if the size or type differs from what was declared; 404 when files are not
         *     stored in Cloudinary (the URL from ``/presign`` then points at S3).
         */
        put: operations["relay_upload_api_v1_uploads_relay__token__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get My Merchant
         * @description The merchant the caller works for.
         *
         *     The owner (``view: owner``) gets everything: status, rejection reason,
         *     documents and hours. Staff (``view: staff``) get the store information
         *     only. 404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not work
         *     for (or none); 422 ``MERCHANT_ID_REQUIRED`` when they work for several
         *     and sent no ``merchant_id``.
         */
        get: operations["get_my_merchant_api_v1_merchants_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Merchants
         * @description Approved merchants within 15 km of lat/lng. No authentication.
         *
         *     ``q`` matches merchant names, typos allowed. ``sort=rating`` puts unrated
         *     merchants last.
         */
        get: operations["list_merchants_api_v1_merchants_get"];
        put?: never;
        /**
         * Create Merchant
         * @description Create a merchant in ``draft``; the caller becomes its owner.
         *
         *     422 ``MERCHANT_CATEGORY_DISABLED`` for a category an admin switched off.
         */
        post: operations["create_merchant_api_v1_merchants_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Update Merchant
         * @description Change the merchant; only the fields sent change. ``hours`` replaces the whole week.
         *
         *     409 ``INVALID_MERCHANT_STATUS`` while ``submitted``; 409 ``CATEGORY_LOCKED``
         *     for a category change after approval; 422 ``MERCHANT_CATEGORY_DISABLED``
         *     for a change to a category an admin switched off.
         */
        patch: operations["update_merchant_api_v1_merchants__merchant_id__patch"];
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Add Document
         * @description Attach a confirmed ``merchant_doc`` upload. Only while ``draft`` or ``rejected``.
         */
        post: operations["add_document_api_v1_merchants__merchant_id__documents_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/submit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Submit Merchant
         * @description Send the merchant for review (``draft`` or ``rejected`` -> ``submitted``).
         *
         *     403 ``PHONE_REQUIRED`` until the owner verifies a phone; 422
         *     ``MERCHANT_INCOMPLETE`` without phone, location, address or payout account
         *     (``details.missing``); 422 ``LICENSE_DOCUMENT_REQUIRED`` without a licence
         *     (a pharmacy needs a ``pharmacy_license``); 422 ``MERCHANT_CATEGORY_DISABLED``
         *     while its category is switched off; 409 ``INVALID_MERCHANT_STATUS`` if
         *     already submitted.
         */
        post: operations["submit_merchant_api_v1_merchants__merchant_id__submit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/staff": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Staff
         * @description Everyone who works for the merchant: the owner first, then staff.
         */
        get: operations["list_staff_api_v1_merchants__merchant_id__staff_get"];
        put?: never;
        /**
         * Invite Staff
         * @description Add a staff member by phone; they then sign in with it (phone code).
         *
         *     Staff handle orders, the menu and the open/closed switch, not the
         *     merchant's settings, staff or earnings. 422 ``INVALID_PHONE``; 409
         *     ``PHONE_NOT_INVITABLE`` for a phone of a customer, courier, owner or admin
         *     account; 409 ``STAFF_ALREADY_ADDED``; 409 ``STAFF_LIMIT_REACHED`` at 20 staff.
         */
        post: operations["invite_staff_api_v1_merchants__merchant_id__staff_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/staff/{staff_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Remove Staff
         * @description Take a staff member off the merchant.
         *
         *     409 ``CANNOT_REMOVE_OWNER``; 404 ``STAFF_NOT_FOUND``.
         */
        delete: operations["remove_staff_api_v1_merchants__merchant_id__staff__staff_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/merchants": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Merchants
         * @description Merchants, least recently updated first by default, so the longest-waiting
         *     submissions lead (``?status=submitted`` is the review queue).
         */
        get: operations["list_merchants_api_v1_admin_merchants_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/merchants/{merchant_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Merchant
         * @description One merchant, with presigned document URLs valid for 5 minutes.
         */
        get: operations["get_merchant_api_v1_admin_merchants__merchant_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/merchants/{merchant_id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Approve Merchant
         * @description ``submitted`` -> ``approved``; pending documents become ``verified``. Audited.
         */
        post: operations["approve_merchant_api_v1_admin_merchants__merchant_id__approve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/merchants/{merchant_id}/reject": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reject Merchant
         * @description ``submitted`` -> ``rejected`` with a reason the owner sees. Audited.
         */
        post: operations["reject_merchant_api_v1_admin_merchants__merchant_id__reject_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/merchants/{merchant_id}/suspend": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suspend Merchant
         * @description ``approved`` -> ``suspended``. Audited.
         */
        post: operations["suspend_merchant_api_v1_admin_merchants__merchant_id__suspend_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/merchants/{merchant_id}/reactivate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reactivate Merchant
         * @description ``suspended`` -> ``approved``. Audited.
         */
        post: operations["reactivate_merchant_api_v1_admin_merchants__merchant_id__reactivate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/merchants/{merchant_id}/commission": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set Merchant Commission
         * @description This merchant's own commission rate, or null for the platform default. Audited.
         *
         *     Needs ``settings.edit``, like the platform rate. Orders already placed keep
         *     the rate they were placed with.
         */
        put: operations["set_merchant_commission_api_v1_admin_merchants__merchant_id__commission_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/merchant-categories": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Admin List Merchant Categories
         * @description Every merchant category, on or off, with its number of merchants.
         */
        get: operations["admin_list_merchant_categories_api_v1_admin_merchant_categories_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/merchant-categories/{category}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Admin Set Merchant Category
         * @description Switch a category on or off. Audited.
         *
         *     Off hides its merchants from customers (browse, search, cart and checkout
         *     refuse them) and refuses new stores in it (422
         *     ``MERCHANT_CATEGORY_DISABLED`` on create, category change and submit).
         *     Nothing is deleted: switching it back on restores everything.
         */
        patch: operations["admin_set_merchant_category_api_v1_admin_merchant_categories__category__patch"];
        trace?: never;
    };
    "/api/v1/merchant-categories": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Active Merchant Categories
         * @description The merchant categories AdamaGo offers now. No authentication.
         *
         *     Customer apps show only these; store registration offers only these.
         */
        get: operations["list_active_merchant_categories_api_v1_merchant_categories_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/store/open": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Open Store
         * @description Take new orders again. 409 ``INVALID_MERCHANT_STATUS`` unless approved.
         *
         *     Customers can order only within the opening hours as well. 404
         *     ``MERCHANT_NOT_FOUND`` for a merchant the caller does not work for; 422
         *     ``MERCHANT_ID_REQUIRED`` when they work for several and sent none.
         */
        post: operations["open_store_api_v1_merchant_store_open_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/store/close": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Close Store
         * @description Pause new orders: checkout refuses the merchant. Orders already placed carry on.
         */
        post: operations["close_store_api_v1_merchant_store_close_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/couriers/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get My Courier
         * @description The caller's courier profile. 404 ``COURIER_NOT_FOUND`` before ``POST /couriers/me``.
         */
        get: operations["get_my_courier_api_v1_couriers_me_get"];
        put?: never;
        /**
         * Create My Courier
         * @description Create the caller's courier profile in ``draft``.
         *
         *     409 ``COURIER_ALREADY_EXISTS`` if there is one already; 422
         *     ``PLATE_NUMBER_NOT_ALLOWED`` for a plate on a bicycle.
         */
        post: operations["create_my_courier_api_v1_couriers_me_post"];
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Update My Courier
         * @description Change the profile; only the fields sent change. Only while ``draft`` or ``rejected``.
         *
         *     409 ``INVALID_COURIER_STATUS`` otherwise. Changing to a bicycle
         *     clears the plate number.
         */
        patch: operations["update_my_courier_api_v1_couriers_me_patch"];
        trace?: never;
    };
    "/api/v1/couriers/me/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Add My Document
         * @description Attach a confirmed ``courier_doc`` upload. Only while ``draft`` or ``rejected``.
         */
        post: operations["add_my_document_api_v1_couriers_me_documents_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/couriers/me/submit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Submit My Courier
         * @description Send the profile for review (``draft`` or ``rejected`` -> ``submitted``).
         *
         *     403 ``PHONE_REQUIRED`` until the courier verifies a phone; 422
         *     ``COURIER_INCOMPLETE`` (``details.missing``) without a national ID number,
         *     or, for a motorbike, bajaj or car, a plate number; 422
         *     ``COURIER_DOCUMENTS_REQUIRED`` (``details.missing``) without ``id_card``,
         *     ``photo`` and ``vehicle_photo``, plus ``driving_license`` and
         *     ``vehicle_registration`` (the libre) for a motorbike, bajaj or car; 409
         *     ``INVALID_COURIER_STATUS`` if already submitted.
         */
        post: operations["submit_my_courier_api_v1_couriers_me_submit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/couriers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Couriers
         * @description Couriers, least recently updated first by default, so the longest-waiting
         *     submissions lead (``?status=submitted`` is the review queue).
         */
        get: operations["list_couriers_api_v1_admin_couriers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/couriers/{courier_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Courier
         * @description One courier, with presigned document URLs valid for 5 minutes.
         */
        get: operations["get_courier_api_v1_admin_couriers__courier_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/couriers/{courier_id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Approve Courier
         * @description ``submitted`` -> ``approved``; pending documents become ``verified``. Audited.
         */
        post: operations["approve_courier_api_v1_admin_couriers__courier_id__approve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/couriers/{courier_id}/reject": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reject Courier
         * @description ``submitted`` -> ``rejected`` with a reason the courier sees. Audited.
         */
        post: operations["reject_courier_api_v1_admin_couriers__courier_id__reject_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/couriers/{courier_id}/suspend": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suspend Courier
         * @description ``approved`` -> ``suspended``; the courier is forced offline and leaves the
         *     online-couriers GEO set at once. Audited.
         */
        post: operations["suspend_courier_api_v1_admin_couriers__courier_id__suspend_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/couriers/{courier_id}/reactivate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reactivate Courier
         * @description ``suspended`` -> ``approved``. The courier stays offline until they go online. Audited.
         */
        post: operations["reactivate_courier_api_v1_admin_couriers__courier_id__reactivate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/sections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Sections */
        get: operations["list_sections_api_v1_merchants__merchant_id__sections_get"];
        put?: never;
        /** Create Section */
        post: operations["create_section_api_v1_merchants__merchant_id__sections_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/sections/{section_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Section
         * @description 409 ``SECTION_NOT_EMPTY`` while products are in it.
         */
        delete: operations["delete_section_api_v1_merchants__merchant_id__sections__section_id__delete"];
        options?: never;
        head?: never;
        /** Update Section */
        patch: operations["update_section_api_v1_merchants__merchant_id__sections__section_id__patch"];
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/catalog/products": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Products
         * @description Every product, inactive and unavailable ones included, by section then sort_order.
         */
        get: operations["list_products_api_v1_merchants__merchant_id__catalog_products_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/products": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Product
         * @description 422 ``INVALID_PLATFORM_CATEGORY``; 404 ``SECTION_NOT_FOUND``; image keys must be
         *     the caller's confirmed ``product_image`` uploads.
         */
        post: operations["create_product_api_v1_merchants__merchant_id__products_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/products/availability": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Bulk Set Availability
         * @description Turn many products on or off at once. All or nothing: 404 ``PRODUCT_NOT_FOUND``
         *     with ``details.missing`` if any id is not this merchant's.
         */
        post: operations["bulk_set_availability_api_v1_merchants__merchant_id__products_availability_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/products/import": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Import Products
         * @description Create up to 500 products at once (a CSV file the client parsed). All or nothing.
         *
         *     Sections are named per row and created when missing. 422
         *     ``PRODUCT_IMPORT_INVALID`` lists every bad row in ``details.rows`` (``row``
         *     is the 0-based index in ``rows``; ``code`` is ``invalid_platform_category``,
         *     ``duplicate_in_file`` or ``product_exists``) and imports nothing.
         *     ``Idempotency-Key`` is required: a retry with the same key and body
         *     returns the first response.
         */
        post: operations["import_products_api_v1_merchants__merchant_id__products_import_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/products/{product_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Product */
        get: operations["get_product_api_v1_merchants__merchant_id__products__product_id__get"];
        put?: never;
        post?: never;
        /**
         * Delete Product
         * @description Deletes the product with its option groups. To hide it, set ``is_active`` false.
         */
        delete: operations["delete_product_api_v1_merchants__merchant_id__products__product_id__delete"];
        options?: never;
        head?: never;
        /**
         * Update Product
         * @description Only the fields sent change; ``image_keys`` replaces the list.
         */
        patch: operations["update_product_api_v1_merchants__merchant_id__products__product_id__patch"];
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/products/{product_id}/availability": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Set Availability
         * @description Set ``is_available`` and/or ``stock_qty`` (null stops stock tracking).
         */
        patch: operations["set_availability_api_v1_merchants__merchant_id__products__product_id__availability_patch"];
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/products/{product_id}/option-groups": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Option Group
         * @description 422 ``INVALID_SELECTION_RANGE`` unless ``min_select <= max_select`` and
         *     ``required`` is true exactly when ``min_select >= 1``.
         */
        post: operations["create_option_group_api_v1_merchants__merchant_id__products__product_id__option_groups_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/option-groups/{group_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Option Group */
        delete: operations["delete_option_group_api_v1_merchants__merchant_id__option_groups__group_id__delete"];
        options?: never;
        head?: never;
        /** Update Option Group */
        patch: operations["update_option_group_api_v1_merchants__merchant_id__option_groups__group_id__patch"];
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/option-groups/{group_id}/options": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Option */
        post: operations["create_option_api_v1_merchants__merchant_id__option_groups__group_id__options_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/options/{option_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Option */
        delete: operations["delete_option_api_v1_merchants__merchant_id__options__option_id__delete"];
        options?: never;
        head?: never;
        /** Update Option */
        patch: operations["update_option_api_v1_merchants__merchant_id__options__option_id__patch"];
        trace?: never;
    };
    "/api/v1/admin/categories": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Admin List Categories
         * @description Every category, inactive ones included, flat, by sort_order.
         */
        get: operations["admin_list_categories_api_v1_admin_categories_get"];
        put?: never;
        /**
         * Admin Create Category
         * @description 409 ``CATEGORY_SLUG_TAKEN``; 422 ``INVALID_PARENT_CATEGORY``. Audited.
         */
        post: operations["admin_create_category_api_v1_admin_categories_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/categories/reorder": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Admin Reorder Categories
         * @description Order the categories under one parent (``sort_order`` 0, 1, 2...). Audited.
         *
         *     422 ``CATEGORY_REORDER_MISMATCH`` unless every sibling is listed exactly once.
         */
        post: operations["admin_reorder_categories_api_v1_admin_categories_reorder_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/categories/{category_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Admin Get Category */
        get: operations["admin_get_category_api_v1_admin_categories__category_id__get"];
        put?: never;
        post?: never;
        /**
         * Admin Delete Category
         * @description 409 ``CATEGORY_IN_USE`` with subcategories or products (deactivate it instead). Audited.
         */
        delete: operations["admin_delete_category_api_v1_admin_categories__category_id__delete"];
        options?: never;
        head?: never;
        /**
         * Admin Update Category
         * @description Only the fields sent change. 422 ``INVALID_PARENT_CATEGORY`` for a cycle. Audited.
         */
        patch: operations["admin_update_category_api_v1_admin_categories__category_id__patch"];
        trace?: never;
    };
    "/api/v1/categories": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Categories
         * @description Active platform categories as a tree. No authentication.
         */
        get: operations["list_categories_api_v1_categories_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{id_or_slug}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Merchant
         * @description An approved merchant by id or slug, with its sections and available products.
         *
         *     No authentication. ``distance_m`` is filled in when both lat and lng are sent.
         */
        get: operations["get_merchant_api_v1_merchants__id_or_slug__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{id_or_slug}/products": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Merchant Products
         * @description An approved merchant's available products, a page at a time, in menu order.
         *
         *     No authentication. Order: sort_order, name, id (stable). 422
         *     ``INVALID_CURSOR`` for a cursor not returned here; an unknown or other
         *     merchant's ``section_id`` gives an empty page.
         */
        get: operations["list_merchant_products_api_v1_merchants__id_or_slug__products_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/products/{product_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Product
         * @description One product customers can see, with its merchant. No authentication.
         *
         *     404 ``PRODUCT_NOT_FOUND`` for anything the merchant page would not list.
         */
        get: operations["get_product_api_v1_products__product_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Search
         * @description Merchant and product names matching ``q`` within 15 km, typos allowed.
         *
         *     No authentication. At most 20 merchants and 20 products, best match first.
         */
        get: operations["search_api_v1_search_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Settings
         * @description The settings in force (the latest version).
         */
        get: operations["get_settings_api_v1_admin_settings_get"];
        /**
         * Update Settings
         * @description Replace every setting but ``parcels`` and ``withdrawals``. Each change creates a new
         *     version; audited with before/after. Those two groups are kept as they are.
         *
         *     Sending the values already in force returns the current version unchanged.
         */
        put: operations["update_settings_api_v1_admin_settings_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/settings/parcels": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Update Parcel Settings
         * @description Replace every parcel (AdamaGo Send) setting. Creates a new version like ``PUT
         *     /admin/settings``, audited with before/after; the other settings are kept as they are.
         *
         *     Sending the values already in force returns the current version unchanged.
         */
        put: operations["update_parcel_settings_api_v1_admin_settings_parcels_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/settings/withdrawals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Update Withdrawal Settings
         * @description Replace the withdrawal settings: minimum, withdrawals per day and fee. Creates a new
         *     version like ``PUT /admin/settings``, audited with before/after; the rest is kept.
         *
         *     Sending the values already in force returns the current version unchanged.
         */
        put: operations["update_withdrawal_settings_api_v1_admin_settings_withdrawals_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/zones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Zones
         * @description Every zone, inactive ones included, by name.
         */
        get: operations["list_zones_api_v1_admin_zones_get"];
        put?: never;
        /**
         * Create Zone
         * @description ``polygon`` is a GeoJSON Polygon, positions ``[longitude, latitude]``.
         *
         *     422 ``ZONE_OUTSIDE_ETHIOPIA``, ``INVALID_POLYGON``; 409 ``ZONE_NAME_TAKEN``. Audited.
         */
        post: operations["create_zone_api_v1_admin_zones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/zones/{zone_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Zone */
        get: operations["get_zone_api_v1_admin_zones__zone_id__get"];
        put?: never;
        post?: never;
        /**
         * Delete Zone
         * @description Audited. To stop deliveries without losing the polygon, set ``is_active`` false.
         */
        delete: operations["delete_zone_api_v1_admin_zones__zone_id__delete"];
        options?: never;
        head?: never;
        /**
         * Update Zone
         * @description Only the fields sent change; same polygon checks as create. Audited.
         */
        patch: operations["update_zone_api_v1_admin_zones__zone_id__patch"];
        trace?: never;
    };
    "/api/v1/zones/check": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Check Zone
         * @description Whether the platform delivers to this point. No authentication.
         */
        get: operations["check_zone_api_v1_zones_check_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/geo/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Search Places
         * @description At most 8 places matching ``q``, small typos allowed; those near the point first.
         *
         *     Landmarks, then the user's saved addresses and recent drop-offs, then an
         *     outside geocoder (skipped when it fails). Places outside the delivery area
         *     come last with ``in_zone`` false. Names are in the ``Accept-Language``
         *     (``am``, ``om``, ``en``), else the account's language. 30 per minute per user.
         */
        get: operations["search_places_api_v1_geo_search_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/geo/reverse": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Reverse Geocode
         * @description A name for a pin: the nearest landmark, else the delivery zone. No authentication.
         */
        get: operations["reverse_geocode_api_v1_geo_reverse_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/landmarks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Landmarks
         * @description Every landmark, inactive ones included, by English name.
         */
        get: operations["list_landmarks_api_v1_admin_landmarks_get"];
        put?: never;
        /**
         * Create Landmark
         * @description 422 ``OUT_OF_RANGE`` for a point outside Ethiopia. Audited.
         */
        post: operations["create_landmark_api_v1_admin_landmarks_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/landmarks/{landmark_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Landmark */
        get: operations["get_landmark_api_v1_admin_landmarks__landmark_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Update Landmark
         * @description Only the fields sent change. ``is_active`` false hides it from search. Audited.
         */
        patch: operations["update_landmark_api_v1_admin_landmarks__landmark_id__patch"];
        trace?: never;
    };
    "/api/v1/cart": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Cart
         * @description The cart grouped by merchant, priced now, with each line's problems.
         *
         *     Problems: ``PRODUCT_UNAVAILABLE``, ``PRICE_CHANGED`` (old and new unit
         *     price), ``MERCHANT_CLOSED``, ``OUT_OF_STOCK`` (with ``available_qty``) and
         *     ``OPTION_INVALID``. An empty cart is returned when there is none.
         */
        get: operations["get_cart_api_v1_cart_get"];
        put?: never;
        post?: never;
        /**
         * Clear Cart
         * @description Remove every line from the cart.
         */
        delete: operations["clear_cart_api_v1_cart_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cart/items": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Add Item
         * @description Add a product; returns the whole cart.
         *
         *     Clients must send an ``Idempotency-Key`` (a new one per tap, the same one
         *     when retrying it): a retried request with the same key and body returns
         *     the first response without adding again; the same key with a different
         *     body is 409 ``IDEMPOTENCY_KEY_REUSED``. Without the header (older
         *     clients) every request adds.
         *
         *     The same product with the same options and note adds to that line's
         *     quantity (at most 50, else 422 ``QUANTITY_LIMIT_EXCEEDED``). Errors: 404
         *     ``PRODUCT_NOT_FOUND``; 409 ``PRODUCT_UNAVAILABLE``, ``OUT_OF_STOCK``,
         *     ``CART_MERCHANT_LIMIT_REACHED`` (items from 3 merchants already); 422
         *     ``OPTION_INVALID`` (unknown or unavailable option, ``details.option_ids``)
         *     and ``OPTION_SELECTION_INVALID`` (a group's min/max, ``details.groups``).
         */
        post: operations["add_item_api_v1_cart_items_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cart/items/{item_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Item
         * @description Remove a line; 404 ``CART_ITEM_NOT_FOUND`` for anyone else's.
         */
        delete: operations["delete_item_api_v1_cart_items__item_id__delete"];
        options?: never;
        head?: never;
        /**
         * Update Item
         * @description Change a line's quantity, options or note; returns the whole cart.
         *
         *     The line is validated again as when added and saved at the current price,
         *     which clears ``PRICE_CHANGED``. A line whose product can no longer be
         *     ordered gets 409 ``PRODUCT_UNAVAILABLE``: delete it instead.
         */
        patch: operations["update_item_api_v1_cart_items__item_id__patch"];
        trace?: never;
    };
    "/api/v1/checkout/quote": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Quote
         * @description Price the cart for a saved address; the quote is valid for 10 minutes.
         *
         *     One group per merchant: subtotal, delivery fee (road distance = straight
         *     line x 1.3), service fee, promo discount (split by subtotal) and total.
         *     Errors: 404 ``ADDRESS_NOT_FOUND``; 409 ``CART_EMPTY``, ``MERCHANT_CLOSED``
         *     (``details.merchant_ids``), ``CART_HAS_PROBLEMS`` (``details.items``, with
         *     the codes ``GET /cart`` reports), ``PROMO_USAGE_LIMIT_REACHED``,
         *     ``PROMO_PER_USER_LIMIT_REACHED``; 422 ``ADDRESS_NOT_SERVED``,
         *     ``DELIVERY_TOO_FAR``, ``BELOW_MIN_ORDER``, ``PROMO_CODE_INVALID``
         *     (``details.reason``), ``PROMO_MIN_SUBTOTAL_NOT_MET``.
         */
        post: operations["quote_api_v1_checkout_quote_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/checkout/place": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Place
         * @description Place the quoted cart: one order per merchant, all ``pending_payment``.
         *
         *     ``Idempotency-Key`` is required. Retrying with the same key and body
         *     within 24 h returns the first response; the same key with another body is
         *     409 ``IDEMPOTENCY_KEY_REUSED``. Stock and availability are checked again
         *     with the products locked, and every amount must equal the quote: 409
         *     ``QUOTE_EXPIRED`` (quote again), ``QUOTE_CHANGED`` (quote again),
         *     ``CART_HAS_PROBLEMS``, ``MERCHANT_CLOSED``, ``CART_EMPTY`` and the promo
         *     limit errors. The cart is emptied.
         */
        post: operations["place_api_v1_checkout_place_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/orders": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Orders
         * @description The customer's own orders, newest first.
         */
        get: operations["list_orders_api_v1_orders_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/orders/{order_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Order
         * @description One of the customer's orders with its status timeline (oldest change first).
         *
         *     While the order is ``picked_up`` or ``on_the_way``, ``delivery_otp`` is
         *     the code the customer gives the courier at the door. 404
         *     ``ORDER_NOT_FOUND`` for a missing order or another customer's.
         */
        get: operations["get_order_api_v1_orders__order_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/orders/{order_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel Order
         * @description Cancel the order while it is ``pending_payment`` or ``payment_confirmed``.
         *
         *     Once the merchant has accepted (or the order is final) the answer is 409
         *     ``INVALID_TRANSITION``; ``details.allowed_next_statuses`` lists what the
         *     customer may still do (nothing). A merchant accepting at the same moment
         *     and this call are serialised on the order row: exactly one wins.
         *
         *     Tracked stock is restored. Unpaid: the checkout's open payment is
         *     cancelled once no order of it still waits for payment. Paid: this order's
         *     total is refunded.
         */
        post: operations["cancel_order_api_v1_orders__order_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/orders": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Merchant Orders
         * @description The merchant's paid orders, newest first; unpaid checkouts never show.
         *
         *     404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not work for; 422
         *     ``MERCHANT_ID_REQUIRED`` when they work for several and sent none.
         */
        get: operations["list_merchant_orders_api_v1_merchant_orders_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/orders/{order_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Merchant Order
         * @description One order. The customer's phone is masked; ``delivery_address`` is null until accepted.
         *
         *     404 ``ORDER_NOT_FOUND`` for another merchant's order, like a missing one.
         */
        get: operations["get_merchant_order_api_v1_merchant_orders__order_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/orders/{order_id}/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Accept Order
         * @description ``payment_confirmed`` -> ``accepted`` with the preparation time (5 to 120 minutes).
         *
         *     409 ``INVALID_TRANSITION`` if the customer cancelled or the accept timeout
         *     rejected the order first: changes to one order run one after the other.
         */
        post: operations["accept_order_api_v1_merchant_orders__order_id__accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/orders/{order_id}/reject": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reject Order
         * @description ``payment_confirmed`` -> ``rejected``: the order's total is refunded and its stock restored.
         *
         *     ``note`` is required with ``OTHER``. A repeated call is 409
         *     ``INVALID_TRANSITION`` and refunds nothing more.
         */
        post: operations["reject_order_api_v1_merchant_orders__order_id__reject_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/orders/{order_id}/preparing": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Mark Preparing
         * @description ``accepted`` -> ``preparing``.
         */
        post: operations["mark_preparing_api_v1_merchant_orders__order_id__preparing_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/orders/{order_id}/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Mark Ready
         * @description ``preparing`` -> ``ready_for_pickup``.
         */
        post: operations["mark_ready_api_v1_merchant_orders__order_id__ready_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/payments/initiate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Initiate
         * @description Start paying for a checkout: returns the provider's checkout URL.
         *
         *     Only the customer who placed the checkout (else 404
         *     ``CHECKOUT_GROUP_NOT_FOUND``), only while every order is
         *     ``pending_payment`` (409 ``ORDERS_NOT_PAYABLE``). An open payment for the
         *     checkout is returned again rather than a second one created; a closed one
         *     is 409 ``PAYMENT_ALREADY_CLOSED``. ``Idempotency-Key`` is required. 502
         *     ``PAYMENT_PROVIDER_ERROR`` when the provider cannot be reached (nothing is
         *     saved; retry).
         */
        post: operations["initiate_api_v1_payments_initiate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/payments/{payment_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Payment Status
         * @description Poll after the checkout page redirects back; the redirect itself proves nothing.
         *
         *     The payment becomes ``succeeded`` only after the server verified it with
         *     the provider; while it is open, polling makes a worker ask the provider
         *     (at most every 5 s). Another customer's payment is 404 ``PAYMENT_NOT_FOUND``.
         */
        get: operations["payment_status_api_v1_payments__payment_id__status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/payments/webhooks/chapa": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Chapa Webhook
         * @description Chapa's webhook, signed with HMAC-SHA256 in ``x-chapa-signature`` or ``chapa-signature``.
         *
         *     Every call is stored. A bad signature is 401 ``INVALID_WEBHOOK_SIGNATURE``;
         *     otherwise 200 at once, and a worker verifies the transaction with Chapa
         *     before acting on it.
         */
        post: operations["chapa_webhook_api_v1_payments_webhooks_chapa_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/refunds": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Refunds
         * @description Refunds, newest first. ``manual_required`` and ``failed`` ones are to do by hand.
         */
        get: operations["list_refunds_api_v1_admin_refunds_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/refunds/{refund_id}/mark-refunded": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Mark Refunded
         * @description Record that a ``manual_required`` or ``failed`` refund was sent by hand. Audited.
         *
         *     ``Idempotency-Key`` is required: a retry with the same key and body
         *     returns the first response. 409 ``INVALID_REFUND_STATUS`` for any other
         *     status (a refund is never marked twice).
         */
        post: operations["mark_refunded_api_v1_admin_refunds__refund_id__mark_refunded_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Payments
         * @description Payment attempts, newest first. 422 ``INVALID_DATE_RANGE`` if from_date > to_date.
         */
        get: operations["list_payments_api_v1_admin_payments_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/promo-codes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Codes
         * @description Every promo code, newest first, with ``used_count``.
         */
        get: operations["list_codes_api_v1_admin_promo_codes_get"];
        put?: never;
        /**
         * Create Code
         * @description ``code`` is stored upper case; 409 ``PROMO_CODE_TAKEN``. Audited.
         */
        post: operations["create_code_api_v1_admin_promo_codes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/promo-codes/{promo_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Code */
        get: operations["get_code_api_v1_admin_promo_codes__promo_id__get"];
        put?: never;
        post?: never;
        /**
         * Delete Code
         * @description Only a code no checkout used (409 ``PROMO_CODE_IN_USE``); else set ``is_active`` false.
         */
        delete: operations["delete_code_api_v1_admin_promo_codes__promo_id__delete"];
        options?: never;
        head?: never;
        /**
         * Update Code
         * @description Only the fields sent change; the result is validated as a whole. Audited.
         */
        patch: operations["update_code_api_v1_admin_promo_codes__promo_id__patch"];
        trace?: never;
    };
    "/api/v1/courier/online": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Go Online
         * @description Start receiving offers. Approved couriers only (409 ``INVALID_COURIER_STATUS``).
         *
         *     Offers come only while a location newer than 2 minutes is on record
         *     (``dispatchable``): send ``POST /courier/location`` regularly.
         */
        post: operations["go_online_api_v1_courier_online_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/offline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Go Offline
         * @description Stop receiving offers; an open offer is declined.
         *
         *     409 ``ACTIVE_DELIVERY_IN_PROGRESS`` while the courier has an unfinished
         *     delivery (one an admin marked failed is finished).
         */
        post: operations["go_offline_api_v1_courier_offline_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/location": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Update Location
         * @description Report the courier's position: at most one call every 3 s (429 ``RATE_LIMITED``).
         *
         *     Points not newer than the stored one (``STALE``) or with ``accuracy_m``
         *     over 100 (``INACCURATE``) are ignored: 200 with ``accepted: false``.
         */
        post: operations["update_location_api_v1_courier_location_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/offers/current": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Current Offer
         * @description The offer waiting for this courier's answer, if any.
         */
        get: operations["current_offer_api_v1_courier_offers_current_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/offers/{offer_id}/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Accept Offer
         * @description Take the order. Atomic: of two couriers accepting one order, exactly one wins.
         *
         *     409 ``OFFER_EXPIRED`` (timed out, declined, withdrawn) or
         *     ``ALREADY_ASSIGNED`` (another courier won); ``COURIER_BUSY`` /
         *     ``COURIER_NOT_AVAILABLE`` if the caller cannot take it. 404
         *     ``OFFER_NOT_FOUND`` for another courier's offer.
         */
        post: operations["accept_offer_api_v1_courier_offers__offer_id__accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/offers/{offer_id}/decline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Decline Offer
         * @description Decline the offer; the order is offered to the next courier at once.
         */
        post: operations["decline_offer_api_v1_courier_offers__offer_id__decline_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/orders/{order_id}/arrived-at-merchant": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Arrived At Merchant
         * @description The assigned courier is at the merchant. Only the first call records the time.
         *
         *     404 ``ORDER_NOT_FOUND`` unless the caller is the order's courier; 409
         *     ``INVALID_DELIVERY_STEP`` once the order has left the merchant.
         */
        post: operations["arrived_at_merchant_api_v1_courier_orders__order_id__arrived_at_merchant_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/orders/{order_id}/picked-up": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Picked Up
         * @description The courier has the order: ``picked_up``, then ``on_the_way``.
         *
         *     The customer's 4-digit delivery code is issued now and shown only in the
         *     customer's order detail. 409 ``ORDER_NOT_READY`` until the merchant marks
         *     the order ready.
         */
        post: operations["picked_up_api_v1_courier_orders__order_id__picked_up_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/orders/{order_id}/arrived-at-customer": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Arrived At Customer
         * @description The courier is at the drop-off (``on_the_way`` only). The first call records the time.
         */
        post: operations["arrived_at_customer_api_v1_courier_orders__order_id__arrived_at_customer_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/orders/{order_id}/deliver": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Deliver
         * @description ``on_the_way`` -> ``delivered``, only with the customer's code.
         *
         *     422 ``INVALID_DELIVERY_OTP`` (``details.attempts_left``) for a wrong code;
         *     the fifth wrong code, and every try after it, is 409
         *     ``DELIVERY_OTP_LOCKED``: the courier must contact support.
         */
        post: operations["deliver_api_v1_courier_orders__order_id__deliver_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/orders/{order_id}/issue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Report Issue
         * @description Report a problem with the delivery; the order is flagged ``needs_attention`` for an admin.
         *
         *     ``note`` is required with ``OTHER``. ``photo_key`` must be the caller's
         *     confirmed ``delivery_issue_photo`` upload. 409 ``INVALID_DELIVERY_STEP``
         *     once the order is finished.
         */
        post: operations["report_issue_api_v1_courier_orders__order_id__issue_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/deliveries": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Delivery History
         * @description The calling courier's delivered orders, newest delivery first, with what each earned.
         *
         *     ``courier_earning_santim`` is the order's courier share; refunds or
         *     adjustments are in ``GET /courier/earnings``. 404 ``COURIER_NOT_FOUND``
         *     without a courier profile.
         */
        get: operations["delivery_history_api_v1_courier_deliveries_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/deliveries/current": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Current Delivery
         * @description The courier's active order (assigned, not yet delivered) and its ``current_step``.
         *
         *     204 when there is none. Lets the app resume a delivery after a restart.
         *     404 ``COURIER_NOT_FOUND`` without a courier profile.
         */
        get: operations["current_delivery_api_v1_courier_deliveries_current_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/orders": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Orders As Admin
         * @description Orders for admins, newest first; with ``needs_attention=true`` the attention queue.
         *
         *     Each order's ``attention`` says why it is there: ``no_courier``,
         *     ``delivery_issue`` (``needs_attention_reason`` is the issue type),
         *     ``otp_locked`` or ``payment_mismatch``. 422 ``INVALID_DATE_RANGE`` when
         *     ``from_date`` is after ``to_date``.
         */
        get: operations["list_orders_as_admin_api_v1_admin_orders_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/orders/{order_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Order As Admin
         * @description One order with its parties, items, status history, payment attempts and refunds,
         *     courier offers and delivery issues. ``allowed_actions`` lists what an admin may do now.
         */
        get: operations["get_order_as_admin_api_v1_admin_orders__order_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/orders/{order_id}/unlock-otp": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Unlock Delivery Otp
         * @description Let the courier try the delivery code again after too many wrong codes. Audited.
         *
         *     The code is unchanged and the ``DELIVERY_OTP_LOCKED`` flag cleared. 409
         *     ``DELIVERY_OTP_NOT_LOCKED`` unless the order is on its way with a locked code.
         */
        post: operations["unlock_delivery_otp_api_v1_admin_orders__order_id__unlock_otp_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/orders/{order_id}/fail": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Fail Order
         * @description Mark the order ``failed`` with a reason (no refund). Releases its courier. Audited.
         *
         *     409 ``INVALID_TRANSITION`` for a finished order.
         */
        post: operations["fail_order_api_v1_admin_orders__order_id__fail_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/orders/{order_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel Order As Admin
         * @description Cancel the order before pickup, refunding ``full``, ``partial`` or ``none``.
         *
         *     A partial refund is ``amount_santim``. Tracked stock is restored and the
         *     courier released. Audited. 409 ``INVALID_TRANSITION`` once picked up; 422
         *     ``REFUND_AMOUNT_INVALID`` for a partial refund not below the order total.
         */
        post: operations["cancel_order_as_admin_api_v1_admin_orders__order_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/orders/{order_id}/reassign": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reassign
         * @description Give the order to ``courier_id``, or (null) take it from its courier and search again.
         *
         *     Only before pickup (409 ``REASSIGN_NOT_ALLOWED``). The courier must be
         *     approved and online (409 ``COURIER_NOT_AVAILABLE``) and free (409
         *     ``COURIER_BUSY``). Clears ``needs_attention``. Audited.
         */
        post: operations["reassign_api_v1_admin_orders__order_id__reassign_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/orders/{order_id}/couriers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Couriers Near Order
         * @description Online couriers near the order's merchant, nearest first (at most 50), for a reassignment.
         *
         *     ``assignable`` couriers can be passed to ``POST /reassign``; busy ones
         *     show their ``active_order_id``.
         */
        get: operations["couriers_near_order_api_v1_admin_orders__order_id__couriers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/live-map": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Live Map
         * @description Online couriers with their last location, and orders from accepted to on the way.
         *
         *     Meant to be polled about every 10 s; each list holds at most 1000 rows
         *     (``truncated``).
         */
        get: operations["live_map_api_v1_admin_live_map_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/orders/{order_id}/reviews": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Review
         * @description Rate the order's merchant or courier (1 to 5, optional comment up to 500 characters).
         *
         *     Once per order and target, only once the order is delivered and within 7
         *     days of delivery. 404 ``ORDER_NOT_FOUND`` (also another customer's order);
         *     409 ``ORDER_NOT_DELIVERED``, ``REVIEW_WINDOW_CLOSED``,
         *     ``REVIEW_ALREADY_EXISTS``, ``NO_COURIER_TO_REVIEW``. The target's
         *     ``rating_avg`` and ``rating_count`` are updated in the same transaction.
         */
        post: operations["create_review_api_v1_orders__order_id__reviews_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/complaints": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List My Complaints
         * @description The caller's complaints, newest first.
         */
        get: operations["list_my_complaints_api_v1_complaints_get"];
        put?: never;
        /**
         * Create Complaint
         * @description File a complaint, optionally about an order the caller is party to.
         *
         *     404 ``ORDER_NOT_FOUND`` for a missing order or one the caller has no part in.
         */
        post: operations["create_complaint_api_v1_complaints_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/complaints/{complaint_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get My Complaint
         * @description One of the caller's complaints with its history. 404 ``COMPLAINT_NOT_FOUND``.
         */
        get: operations["get_my_complaint_api_v1_complaints__complaint_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/complaints": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Complaints
         * @description All complaints, newest first.
         */
        get: operations["list_complaints_api_v1_admin_complaints_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/complaints/{complaint_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Complaint */
        get: operations["get_complaint_api_v1_admin_complaints__complaint_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/complaints/{complaint_id}/assign": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Assign Complaint
         * @description Assign to ``admin_id`` (default: the caller). Audited.
         *
         *     422 ``ASSIGNEE_NOT_ADMIN``; 409 ``COMPLAINT_CLOSED``.
         */
        post: operations["assign_complaint_api_v1_admin_complaints__complaint_id__assign_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/complaints/{complaint_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Change Complaint Status
         * @description ``open`` -> ``in_progress`` | ``resolved`` | ``rejected``; ``in_progress`` -> the last two.
         *
         *     Closing needs ``resolution_note`` (422 ``RESOLUTION_NOTE_REQUIRED``). 409
         *     ``INVALID_COMPLAINT_TRANSITION`` with ``details.allowed_next_statuses``.
         *     An unassigned complaint is assigned to the caller. Audited.
         */
        post: operations["change_complaint_status_api_v1_admin_complaints__complaint_id__status_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/complaints/{complaint_id}/notes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Add Complaint Note
         * @description Add an internal note (``note_added`` event), also on a closed complaint. Audited.
         *
         *     Whoever filed the complaint never sees notes.
         */
        post: operations["add_complaint_note_api_v1_admin_complaints__complaint_id__notes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/complaints/{complaint_id}/order": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Link Complaint Order
         * @description Link the complaint to ``order_id``, or unlink it with null. Audited.
         *
         *     404 ``ORDER_NOT_FOUND``; 409 ``COMPLAINT_CLOSED`` once it is resolved or rejected.
         */
        post: operations["link_complaint_order_api_v1_admin_complaints__complaint_id__order_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/earnings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Merchant Earnings
         * @description Daily earnings of the owner's merchant from the ledger, ``from`` to ``to`` inclusive.
         *
         *     Days are Africa/Addis_Ababa days; every day of the range is listed.
         *     Orders count on the day they were delivered. ``net`` is subtotal minus
         *     commission, plus refund reversals; ``pending_payout_santim`` is the
         *     current balance not yet paid out. 422 ``INVALID_DATE_RANGE`` when
         *     ``from`` is after ``to`` or the range is longer than 366 days; 404
         *     ``MERCHANT_NOT_FOUND``.
         */
        get: operations["merchant_earnings_api_v1_merchant_earnings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/earnings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Courier Earnings
         * @description Daily delivery earnings of the calling courier, like ``GET /merchant/earnings``.
         *
         *     ``gross`` is the courier's share of delivery fees; ``commission`` is
         *     always zero. 404 ``COURIER_NOT_FOUND`` without a courier profile.
         */
        get: operations["courier_earnings_api_v1_courier_earnings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/ledger/customer-balances": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Customer Balances
         * @description Customer accounts with a non-zero ledger balance, largest first (admins only).
         *
         *     A positive balance is money a customer paid that was neither delivered
         *     nor refunded nor settled; after every final order it should be zero, so
         *     any row here needs a look.
         */
        get: operations["customer_balances_api_v1_admin_ledger_customer_balances_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Payouts
         * @description Payouts, newest first.
         */
        get: operations["list_payouts_api_v1_admin_payouts_get"];
        put?: never;
        /**
         * Create Payout
         * @description Reserve a payout for a merchant or courier (``requested``). Audited.
         *
         *     ``Idempotency-Key`` is required. 404 ``MERCHANT_NOT_FOUND`` /
         *     ``COURIER_NOT_FOUND``; 409 ``PAYOUT_EXCEEDS_BALANCE`` when the amount is
         *     more than the party's ledger balance minus its payouts already requested
         *     (``details.available_santim``). Unlike a withdrawal it may include money
         *     that is still pending.
         */
        post: operations["create_payout_api_v1_admin_payouts_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/balances": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Party Balances
         * @description Merchant or courier balances, largest first: what the platform owes each one.
         *
         *     ``available_santim`` is what ``POST /admin/payouts`` may still take.
         */
        get: operations["party_balances_api_v1_admin_payouts_balances_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/batches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Batches
         * @description The automatic weekly runs, newest first. Their payouts: ``?batch_id=``.
         */
        get: operations["list_batches_api_v1_admin_payouts_batches_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/account-changes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Account Changes
         * @description Every payout account entered or changed, newest first. Numbers are masked.
         */
        get: operations["list_account_changes_api_v1_admin_payouts_account_changes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/funds-check": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Funds Check
         * @description What the open payouts need, against the bank balance finance last reported.
         */
        get: operations["funds_check_api_v1_admin_payouts_funds_check_get"];
        put?: never;
        /**
         * Report Funds
         * @description Report what is in the platform's bank account now. Audited.
         */
        post: operations["report_funds_api_v1_admin_payouts_funds_check_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/accounts/{party_type}/{party_id}/approve-name": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Approve Account Name
         * @description Accept an account holder's name that is not the payee's own, with a reason. Audited.
         *
         *     Holds until the account next changes. 404 ``PAYOUT_ACCOUNT_NOT_FOUND``
         *     without an account; ``MERCHANT_NOT_FOUND`` / ``COURIER_NOT_FOUND``.
         */
        post: operations["approve_account_name_api_v1_admin_payouts_accounts__party_type___party_id__approve_name_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/{payout_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Payout
         * @description One payout with its ``history``.
         */
        get: operations["get_payout_api_v1_admin_payouts__payout_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/{payout_id}/start": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start Payout
         * @description ``requested`` -> ``processing``: the money is about to be sent. Audited.
         *
         *     It can no longer be cancelled. 409 ``INVALID_PAYOUT_STATUS`` unless it is
         *     ``requested``; 409 ``PAYOUT_EXCEEDS_BALANCE`` as for ``mark-paid``.
         */
        post: operations["start_payout_api_v1_admin_payouts__payout_id__start_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/{payout_id}/fail": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Fail Payout
         * @description The transfer did not go through: the amount returns to the payee's balance. Audited.
         *
         *     The payee gets a push and an SMS. 409 ``INVALID_PAYOUT_STATUS`` unless it
         *     is ``requested`` or ``processing``.
         */
        post: operations["fail_payout_api_v1_admin_payouts__payout_id__fail_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/{payout_id}/mark-paid": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Mark Paid
         * @description Record that the money was sent (bank or Telebirr, with its reference). Audited.
         *
         *     Writes the payout's ledger entries. ``Idempotency-Key`` is required: a
         *     retry with the same key and body returns the first response. 409
         *     ``INVALID_PAYOUT_STATUS`` unless the payout is ``requested`` or
         *     ``processing`` (a payout is never paid twice); 409
         *     ``PAYOUT_EXCEEDS_BALANCE`` if a refund has dropped the balance below the
         *     amount. The payee gets a push and an SMS.
         */
        post: operations["mark_paid_api_v1_admin_payouts__payout_id__mark_paid_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/payouts/{payout_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel Payout
         * @description Cancel a ``requested`` payout, releasing its amount. Audited.
         *
         *     409 ``INVALID_PAYOUT_STATUS`` unless it is ``requested``.
         */
        post: operations["cancel_payout_api_v1_admin_payouts__payout_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/payouts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Courier Payouts
         * @description The calling courier's payouts in every status, newest first.
         *
         *     404 ``COURIER_NOT_FOUND`` without a courier profile.
         */
        get: operations["courier_payouts_api_v1_courier_payouts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/payouts/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Courier Payout Summary
         * @description Available and pending balance, withdrawal rules, next weekly payout and payout account.
         *
         *     404 ``COURIER_NOT_FOUND`` without a courier profile.
         */
        get: operations["courier_payout_summary_api_v1_courier_payouts_summary_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/payouts/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Update Courier Payout Settings
         * @description Switch the automatic weekly payout on or off. 404 ``COURIER_NOT_FOUND``.
         */
        patch: operations["update_courier_payout_settings_api_v1_courier_payouts_settings_patch"];
        trace?: never;
    };
    "/api/v1/courier/payouts/withdraw": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Courier Withdraw
         * @description Withdraw part of the available balance. The amount is reserved at once.
         *
         *     ``Idempotency-Key`` is required: a retry returns the first response. 404
         *     ``COURIER_NOT_FOUND`` / ``PAYOUT_ACCOUNT_NOT_FOUND``; 422
         *     ``WITHDRAWAL_BELOW_MINIMUM``; 409 ``PAYEE_NOT_ACTIVE``,
         *     ``WITHDRAWALS_PAUSED`` (24 h after the account changed),
         *     ``PAYOUT_ACCOUNT_UNVERIFIED``, ``WITHDRAWAL_LIMIT_REACHED`` or
         *     ``AVAILABLE_BALANCE_TOO_LOW``.
         */
        post: operations["courier_withdraw_api_v1_courier_payouts_withdraw_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Admin Me
         * @description The signed-in admin's role and permissions. Any admin may call it, whatever their role.
         */
        get: operations["get_admin_me_api_v1_admin_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Roles
         * @description Every admin role with its permissions, by name.
         */
        get: operations["list_roles_api_v1_admin_roles_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/admins": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Admins
         * @description Admin accounts. ``status=suspended`` lists the deactivated ones.
         */
        get: operations["list_admins_api_v1_admin_admins_get"];
        put?: never;
        /**
         * Create Admin
         * @description Create an admin with an initial password and a role. Audited.
         *
         *     409 ``EMAIL_TAKEN`` / ``PHONE_TAKEN``; 422 ``INVALID_PHONE``,
         *     ``ADMIN_ROLE_NOT_FOUND``.
         */
        post: operations["create_admin_api_v1_admin_admins_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/admins/{admin_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Admin
         * @description One admin. 404 ``ADMIN_NOT_FOUND`` (also for a user who is not an admin).
         */
        get: operations["get_admin_api_v1_admin_admins__admin_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/admins/{admin_id}/role": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Assign Role
         * @description Give the admin another role. Audited.
         *
         *     409 ``SELF_CHANGE_NOT_ALLOWED`` for your own account; 409
         *     ``LAST_SUPER_ADMIN`` when it would leave no active super admin; 422
         *     ``ADMIN_ROLE_NOT_FOUND``.
         */
        put: operations["assign_role_api_v1_admin_admins__admin_id__role_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/admins/{admin_id}/deactivate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Deactivate Admin
         * @description ``active`` -> ``suspended``: the admin is signed out everywhere and cannot sign in. Audited.
         *
         *     409 ``INVALID_ADMIN_STATUS``, ``SELF_CHANGE_NOT_ALLOWED``, ``LAST_SUPER_ADMIN``.
         */
        post: operations["deactivate_admin_api_v1_admin_admins__admin_id__deactivate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/admins/{admin_id}/reactivate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reactivate Admin
         * @description ``suspended`` -> ``active``. Audited. 409 ``INVALID_ADMIN_STATUS``.
         */
        post: operations["reactivate_admin_api_v1_admin_admins__admin_id__reactivate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/stats/overview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Overview
         * @description Totals and today's activity for the admin dashboard. Cached for 30 s
         *     (``generated_at`` says when the numbers were computed).
         */
        get: operations["get_overview_api_v1_admin_stats_overview_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/customers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Customers
         * @description Customer accounts, newest first by default.
         *
         *     Their orders: ``GET /admin/orders?customer_id=``.
         */
        get: operations["list_customers_api_v1_admin_customers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/customers/{customer_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Customer
         * @description One customer with order totals. 404 ``CUSTOMER_NOT_FOUND``.
         */
        get: operations["get_customer_api_v1_admin_customers__customer_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/customers/{customer_id}/suspend": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suspend Customer
         * @description ``active`` -> ``suspended``: signed out everywhere, cannot sign in or order. Audited.
         *
         *     409 ``INVALID_CUSTOMER_STATUS`` unless active.
         */
        post: operations["suspend_customer_api_v1_admin_customers__customer_id__suspend_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/customers/{customer_id}/reactivate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reactivate Customer
         * @description ``suspended`` -> ``active``. Audited. 409 ``INVALID_CUSTOMER_STATUS`` unless suspended.
         */
        post: operations["reactivate_customer_api_v1_admin_customers__customer_id__reactivate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/audit-logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Audit Logs
         * @description Admin actions, newest first by default. Days are Africa/Addis_Ababa days.
         *
         *     422 ``INVALID_DATE_RANGE`` when ``from`` is after ``to``.
         */
        get: operations["list_audit_logs_api_v1_admin_audit_logs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/audit-logs/entity-types": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Entity Types
         * @description The entity types that have audit rows, for the filter.
         */
        get: operations["list_entity_types_api_v1_admin_audit_logs_entity_types_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reports/sales": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Sales
         * @description Orders and delivered money per day, week (from Monday) or month of the order date.
         *
         *     422 ``INVALID_DATE_RANGE`` or ``REPORT_RANGE_TOO_LONG`` (over 366 days).
         */
        get: operations["sales_api_v1_admin_reports_sales_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reports/parcels": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Parcels
         * @description AdamaGo Send by the day (week, month) parcels were created: paid, delivered, returned,
         *     cancelled, refused and failed counts, revenue and its split, cancellation fees.
         */
        get: operations["parcels_api_v1_admin_reports_parcels_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reports/merchants": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Merchants
         * @description Per merchant: paid orders placed in the range and how they ended, GMV and commission.
         */
        get: operations["merchants_api_v1_admin_reports_merchants_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reports/couriers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Couriers
         * @description Per courier: offers made in the range and their answers, deliveries, earnings, speed.
         */
        get: operations["couriers_api_v1_admin_reports_couriers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reports/cancellations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Cancellations
         * @description Orders placed in the range that were cancelled, rejected or failed, grouped by reason.
         */
        get: operations["cancellations_api_v1_admin_reports_cancellations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reports/commission": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Commission
         * @description Commission booked in the ledger in the range, per merchant.
         */
        get: operations["commission_api_v1_admin_reports_commission_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reports/settlement": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Settlement
         * @description Per merchant or courier: opening balance, movements by kind and closing balance.
         */
        get: operations["settlement_api_v1_admin_reports_settlement_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reports/exports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Exports
         * @description The caller's exports, newest first.
         */
        get: operations["list_exports_api_v1_admin_reports_exports_get"];
        put?: never;
        /**
         * Create Export
         * @description A CSV of one report. Money columns are ETB with two decimals.
         *
         *     Up to 31 days: generated now, 201 with ``status`` ``ready`` and a
         *     ``download_url`` (``failed`` if storage refused it). Longer: 202
         *     ``pending``, generated by the worker; poll ``GET /exports/{id}``.
         */
        post: operations["create_export_api_v1_admin_reports_exports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reports/exports/{export_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Export
         * @description One of the caller's exports; when ``ready``, a fresh ``download_url`` (5 minutes).
         */
        get: operations["get_export_api_v1_admin_reports_exports__export_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/payouts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Merchant Payouts
         * @description The owner's merchant's payouts in every status, newest first.
         *
         *     404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not own; 422
         *     ``MERCHANT_ID_REQUIRED`` when they own several and sent none.
         */
        get: operations["merchant_payouts_api_v1_merchant_payouts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/payouts/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Merchant Payout Summary
         * @description As ``GET /courier/payouts/summary``, for the owner's merchant. Errors as the list.
         */
        get: operations["merchant_payout_summary_api_v1_merchant_payouts_summary_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchant/payouts/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Update Merchant Payout Settings
         * @description Switch the automatic weekly payout on or off. Owner only.
         */
        patch: operations["update_merchant_payout_settings_api_v1_merchant_payouts_settings_patch"];
        trace?: never;
    };
    "/api/v1/merchant/payouts/withdraw": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Merchant Withdraw
         * @description Withdraw part of the merchant's available balance. Owner only.
         *
         *     Rules and errors as ``POST /courier/payouts/withdraw``; 404
         *     ``MERCHANT_NOT_FOUND`` for a merchant the caller does not own.
         */
        post: operations["merchant_withdraw_api_v1_merchant_payouts_withdraw_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/payout-options": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Payout Options
         * @description What a payout account may be: the banks to choose from, and whether Telebirr is offered.
         */
        get: operations["payout_options_api_v1_payout_options_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/couriers/me/payout-account": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Courier Payout Account
         * @description Where the calling courier's payouts are sent.
         *
         *     404 ``COURIER_NOT_FOUND`` without a courier profile; 404
         *     ``PAYOUT_ACCOUNT_NOT_FOUND`` until one is entered.
         */
        get: operations["get_courier_payout_account_api_v1_couriers_me_payout_account_get"];
        /**
         * Put Courier Payout Account
         * @description Enter or replace the account the courier is paid to. Required to submit for review.
         *
         *     404 ``COURIER_NOT_FOUND`` without a courier profile.
         *
         *     ``method`` ``bank_transfer`` needs ``bank_name`` and ``account_number``;
         *     ``telebirr`` needs ``telebirr_phone``. The other method's fields are a 422
         *     ``VALIDATION_FAILED``; a Telebirr number that is not an Ethiopian mobile
         *     is a 422 ``INVALID_PHONE``. A bank (or Telebirr) that is not in
         *     ``GET /payout-options`` is a 422 ``PAYOUT_DESTINATION_UNSUPPORTED``.
         *     Payouts requested from now on go to the new account.
         *
         *     Once approved, or with any earnings, a change needs ``otp_code`` from the
         *     ``/otp`` endpoint (409 ``PAYOUT_OTP_REQUIRED``, 422 ``OTP_INVALID`` or ``OTP_EXPIRED``),
         *     pauses withdrawals for 24 hours and is confirmed by SMS. Sending the saved
         *     values again changes nothing.
         */
        put: operations["put_courier_payout_account_api_v1_couriers_me_payout_account_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/couriers/me/payout-account/otp": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Request Courier Payout Account Otp
         * @description Text the code that confirms a change to the payout account to the courier's phone.
         *
         *     404 ``COURIER_NOT_FOUND``; 403 ``PHONE_REQUIRED`` without a phone; 429
         *     when codes are asked for too often.
         */
        post: operations["request_courier_payout_account_otp_api_v1_couriers_me_payout_account_otp_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/payout-account": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Merchant Payout Account
         * @description Where the merchant's payouts are sent. Owner only (staff get 403 ``FORBIDDEN``).
         *
         *     404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not own; 404
         *     ``PAYOUT_ACCOUNT_NOT_FOUND`` until one is entered.
         */
        get: operations["get_merchant_payout_account_api_v1_merchants__merchant_id__payout_account_get"];
        /**
         * Put Merchant Payout Account
         * @description Enter or replace the account the merchant is paid to. Required to submit for review.
         *
         *     Owner only (staff get 403 ``FORBIDDEN``); 404 ``MERCHANT_NOT_FOUND`` for a
         *     merchant the caller does not own.
         *
         *     ``method`` ``bank_transfer`` needs ``bank_name`` and ``account_number``;
         *     ``telebirr`` needs ``telebirr_phone``. The other method's fields are a 422
         *     ``VALIDATION_FAILED``; a Telebirr number that is not an Ethiopian mobile
         *     is a 422 ``INVALID_PHONE``. A bank (or Telebirr) that is not in
         *     ``GET /payout-options`` is a 422 ``PAYOUT_DESTINATION_UNSUPPORTED``.
         *     Payouts requested from now on go to the new account.
         *
         *     Once approved, or with any earnings, a change needs ``otp_code`` from the
         *     ``/otp`` endpoint (409 ``PAYOUT_OTP_REQUIRED``, 422 ``OTP_INVALID`` or ``OTP_EXPIRED``),
         *     pauses withdrawals for 24 hours and is confirmed by SMS. Sending the saved
         *     values again changes nothing.
         */
        put: operations["put_merchant_payout_account_api_v1_merchants__merchant_id__payout_account_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/merchants/{merchant_id}/payout-account/otp": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Request Merchant Payout Account Otp
         * @description Text the code that confirms a change to the payout account to the owner's phone.
         *
         *     404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not own; 403
         *     ``PHONE_REQUIRED`` without a phone; 429 when codes are asked for too often.
         */
        post: operations["request_merchant_payout_account_otp_api_v1_merchants__merchant_id__payout_account_otp_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/couriers/{courier_id}/bonuses": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Courier Bonuses
         * @description One courier's bonuses, newest first. 404 ``COURIER_NOT_FOUND``.
         */
        get: operations["list_courier_bonuses_api_v1_admin_couriers__courier_id__bonuses_get"];
        put?: never;
        /**
         * Grant Courier Bonus
         * @description Give a courier a bonus. All of it is theirs: no commission or share is taken.
         *
         *     Credited to the courier's balance at once and paid out with their next
         *     payout. ``Idempotency-Key`` is required. Audited. 404 ``COURIER_NOT_FOUND``.
         */
        post: operations["grant_courier_bonus_api_v1_admin_couriers__courier_id__bonuses_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/bonuses": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List My Bonuses
         * @description The calling courier's bonuses, newest first. They are in the earnings'
         *     ``adjustments_santim`` too. 404 ``COURIER_NOT_FOUND`` before registering.
         */
        get: operations["list_my_bonuses_api_v1_courier_bonuses_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/parcels/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Parcel Config
         * @description Whether AdamaGo Send is on, and the fees and limits to show before sending.
         *
         *     Answers even when parcels are off (``enabled`` false), so the app can hide
         *     every way in.
         */
        get: operations["parcel_config_api_v1_parcels_config_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/parcels/quote": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Quote
         * @description Price a parcel of ``size`` from ``pickup`` to ``dropoff``; valid for 10 minutes.
         *
         *     The road distance is the straight line x 1.3, as for orders. Errors: 403
         *     ``PARCELS_DISABLED``; 422 ``PICKUP_NOT_SERVED``, ``DROPOFF_NOT_SERVED``
         *     (outside every active zone), ``PARCEL_TOO_FAR`` (``details.distance_m``,
         *     ``details.max_distance_m``). ``eligible_vehicle_types`` lists the courier
         *     vehicles that may carry it.
         */
        post: operations["quote_api_v1_parcels_quote_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/parcels": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Parcels
         * @description The caller's own parcels, newest first.
         */
        get: operations["list_parcels_api_v1_parcels_get"];
        put?: never;
        /**
         * Create Parcel
         * @description Create the quoted parcel in ``pending_payment``, priced exactly as quoted.
         *
         *     ``Idempotency-Key`` is required: the same key and body within 24 h return
         *     the first response; the same key with another body is 409
         *     ``IDEMPOTENCY_KEY_REUSED``. A quote is used once. Errors: 403
         *     ``PHONE_REQUIRED``, ``PARCELS_DISABLED``; 409 ``QUOTE_EXPIRED`` (missing,
         *     expired, used, or the settings changed: quote again); 422
         *     ``INVALID_PHONE`` (``details.field``), ``RECIPIENT_IS_SENDER``,
         *     ``DECLARED_VALUE_TOO_HIGH``, ``PROHIBITED_ITEMS_NOT_CONFIRMED``; for
         *     ``photo_keys``, the upload errors (404 ``UPLOAD_NOT_FOUND``, 422
         *     ``UPLOAD_PURPOSE_MISMATCH``, ``UPLOAD_NOT_CONFIRMED``).
         */
        post: operations["create_parcel_api_v1_parcels_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/parcels/{parcel_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Parcel
         * @description One of the caller's parcels with its status history (oldest change first).
         *
         *     404 ``PARCEL_NOT_FOUND`` for a missing parcel or another sender's.
         */
        get: operations["get_parcel_api_v1_parcels__parcel_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/parcels/{parcel_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel Parcel
         * @description Cancel before pickup. Free (full refund) while unpaid or searching; once a courier is
         *     assigned the sender is refunded minus the cancellation fee, which the courier keeps.
         *     409 ``PARCEL_NOT_CANCELLABLE`` once picked up.
         */
        post: operations["cancel_parcel_api_v1_parcels__parcel_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parcels": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Parcels As Admin
         * @description Parcels for admins (``orders.view``), newest first (the attention queue oldest first).
         *
         *     422 ``INVALID_DATE_RANGE`` when ``from_date`` is after ``to_date``.
         */
        get: operations["list_parcels_as_admin_api_v1_admin_parcels_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parcels/{parcel_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Parcel As Admin
         * @description Everything about one parcel: history, attention, waits (minutes over the free wait and
         *     what they would cost; not charged), issues and photos, payment and refunds, fees, codes
         *     and their attempts, and the ``allowed_actions``.
         */
        get: operations["get_parcel_as_admin_api_v1_admin_parcels__parcel_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parcels/{parcel_id}/return": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Return Parcel
         * @description Send a carried parcel back with the same courier: the sender gets a new code by push
         *     and SMS; the return fee (``return_fee_bps`` of the price) is recorded, not charged.
         *     409 ``PARCEL_RETURN_NOT_ALLOWED``.
         */
        post: operations["return_parcel_api_v1_admin_parcels__parcel_id__return_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parcels/{parcel_id}/fail": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Fail Parcel
         * @description ``failed``. By default the sender is refunded in full and a courier who had picked it up
         *     is paid by the platform. With ``refund`` partial or none, a paid parcel needs a
         *     ``settlement`` (422 ``SETTLEMENT_REQUIRED``, checked before any refund):
         *     ``retain_platform`` or ``compensate_courier`` (422 ``SETTLEMENT_NEEDS_COURIER`` without a
         *     courier). 409 ``REFUND_EXCEEDS_PAYMENT``, ``INVALID_PARCEL_TRANSITION``.
         */
        post: operations["fail_parcel_api_v1_admin_parcels__parcel_id__fail_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parcels/{parcel_id}/refund": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Refund Parcel
         * @description A goodwill refund to the sender, in any status, funded by the platform (the courier
         *     keeps its earning). ``amount_santim`` null refunds everything still refundable. 409
         *     ``PARCEL_NOT_REFUNDABLE``, ``REFUND_EXCEEDS_PAYMENT``, ``IDEMPOTENCY_KEY_REUSED``.
         */
        post: operations["refund_parcel_api_v1_admin_parcels__parcel_id__refund_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parcels/{parcel_id}/resolve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Resolve Parcel
         * @description Clear the attention flag (e.g. a refusal was checked); nothing else changes.
         *     409 ``PARCEL_NOT_FLAGGED``.
         */
        post: operations["resolve_parcel_api_v1_admin_parcels__parcel_id__resolve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parcels/{parcel_id}/unlock-otp": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Unlock Parcel Code
         * @description Like ``POST /admin/orders/{id}/unlock-otp``: reset the wrong-code count of the locked
         *     pickup or delivery code (the code is unchanged) and clear the flag. Audited.
         *     409 ``PARCEL_CODE_NOT_LOCKED``.
         */
        post: operations["unlock_parcel_code_api_v1_admin_parcels__parcel_id__unlock_otp_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parcels/{parcel_id}/reassign": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reassign Parcel
         * @description Before pickup: give it to a courier whose vehicle fits, or search again. 409
         *     ``REASSIGN_NOT_ALLOWED``, ``COURIER_NOT_AVAILABLE`` (also a vehicle that does not fit).
         */
        post: operations["reassign_parcel_api_v1_admin_parcels__parcel_id__reassign_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcel-offers/current": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Current Parcel Offer
         * @description The parcel offered to the courier: areas, size, distances and earning only.
         */
        get: operations["current_parcel_offer_api_v1_courier_parcel_offers_current_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcel-offers/{offer_id}/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Accept Parcel Offer
         * @description Take the offered parcel: full addresses and phones from now on. 409 ``OFFER_EXPIRED``,
         *     ``ALREADY_ASSIGNED``, ``COURIER_BUSY``, ``COURIER_NOT_AVAILABLE``.
         */
        post: operations["accept_parcel_offer_api_v1_courier_parcel_offers__offer_id__accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcel-offers/{offer_id}/decline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Decline Parcel Offer */
        post: operations["decline_parcel_offer_api_v1_courier_parcel_offers__offer_id__decline_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcels/current": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Current Parcel
         * @description The courier's parcel in progress, with its ``current_step``; 204 when none.
         */
        get: operations["current_parcel_api_v1_courier_parcels_current_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcels/{parcel_id}/arrived-at-pickup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Arrived At Pickup
         * @description ``courier_assigned`` -> ``courier_at_pickup``; the wait timer starts.
         */
        post: operations["arrived_at_pickup_api_v1_courier_parcels__parcel_id__arrived_at_pickup_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcels/{parcel_id}/picked-up": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Picked Up
         * @description With the sender's pickup code and a photo: ``picked_up``, then ``on_the_way``. The
         *     recipient gets the delivery code by SMS. 422 ``INVALID_PARCEL_CODE``
         *     (``details.attempts_left``); 409 ``PARCEL_CODE_LOCKED`` after 5 wrong codes.
         */
        post: operations["picked_up_api_v1_courier_parcels__parcel_id__picked_up_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcels/{parcel_id}/refuse": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Refuse Parcel
         * @description At the pickup point: ``refused_at_pickup``. The sender is refunded minus the
         *     cancellation fee, which the courier keeps.
         */
        post: operations["refuse_parcel_api_v1_courier_parcels__parcel_id__refuse_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcels/{parcel_id}/arrived-at-dropoff": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Arrived At Dropoff
         * @description ``on_the_way`` -> ``at_dropoff`` (while returning: back at the sender); the wait
         *     timer starts.
         */
        post: operations["arrived_at_dropoff_api_v1_courier_parcels__parcel_id__arrived_at_dropoff_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcels/{parcel_id}/deliver": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Deliver Parcel
         * @description With the code: ``delivered`` (or ``returned`` while returning). 422
         *     ``INVALID_PARCEL_CODE``; 409 ``PARCEL_CODE_LOCKED`` after 5 wrong codes.
         */
        post: operations["deliver_parcel_api_v1_courier_parcels__parcel_id__deliver_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcels/{parcel_id}/issue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Report Parcel Issue
         * @description Report a problem; the parcel is flagged for an admin (its status does not change).
         */
        post: operations["report_parcel_issue_api_v1_courier_parcels__parcel_id__issue_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courier/parcel-earnings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Parcel Earnings
         * @description The courier's parcel credits, newest first: each parcel earning and each cancellation
         *     fee is its own line.
         */
        get: operations["parcel_earnings_api_v1_courier_parcel_earnings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/public/parcels/track/{token}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Track Parcel
         * @description The recipient's tracking link (no sign-in): status only, no names or addresses.
         */
        get: operations["track_parcel_api_v1_public_parcels_track__token__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * ActorRole
         * @description Who changed an order's status. Merchant owners and staff are both ``merchant``.
         * @enum {string}
         */
        ActorRole: "customer" | "merchant" | "courier" | "admin" | "system";
        /** AddressCreateIn */
        AddressCreateIn: {
            label: components["schemas"]["AddressLabel"];
            /**
             * Latitude
             * @example 8.5414
             */
            latitude: number;
            /**
             * Longitude
             * @example 39.2689
             */
            longitude: number;
            /** Address Text */
            address_text: string;
            /** Landmark */
            landmark?: string | null;
            /**
             * Instructions
             * @description Notes for the courier.
             */
            instructions?: string | null;
            /**
             * Is Default
             * @description True makes this the default and unsets the previous one.
             * @default false
             */
            is_default: boolean;
        };
        /**
         * AddressLabel
         * @enum {string}
         */
        AddressLabel: "home" | "work" | "other";
        /** AddressListOut */
        AddressListOut: {
            /**
             * Items
             * @description The default address first, then oldest first.
             */
            items: components["schemas"]["AddressOut"][];
        };
        /** AddressOut */
        AddressOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            label: components["schemas"]["AddressLabel"];
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Address Text */
            address_text: string;
            /** Landmark */
            landmark: string | null;
            /** Instructions */
            instructions: string | null;
            /** Is Default */
            is_default: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * AddressUpdateIn
         * @description Only the fields sent change. ``latitude`` and ``longitude`` are sent together.
         */
        AddressUpdateIn: {
            label?: components["schemas"]["AddressLabel"] | null;
            /** Latitude */
            latitude?: number | null;
            /** Longitude */
            longitude?: number | null;
            /** Address Text */
            address_text?: string | null;
            /**
             * Landmark
             * @description Send null to remove it.
             */
            landmark?: string | null;
            /**
             * Instructions
             * @description Send null to remove it.
             */
            instructions?: string | null;
            /** Is Default */
            is_default?: boolean | null;
        };
        /** AdminCancelIn */
        AdminCancelIn: {
            /** Reason */
            reason: string;
            refund: components["schemas"]["RefundChoice"];
            /**
             * Amount Santim
             * @description Required with partial (less than the order total); not allowed otherwise.
             */
            amount_santim?: number | null;
            /** @description Required with partial or none when the customer has paid for the order (422 SETTLEMENT_REQUIRED otherwise). */
            settlement?: components["schemas"]["SettlementIn"] | null;
        };
        /** AdminCourierBonusOut */
        AdminCourierBonusOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Amount Santim */
            amount_santim: number;
            /** Reason */
            reason: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Courier Id
             * Format: uuid
             */
            courier_id: string;
            /**
             * Granted By Admin Id
             * Format: uuid
             */
            granted_by_admin_id: string;
            /**
             * Granted By Name
             * @description The admin's name, or email when unnamed.
             */
            granted_by_name: string | null;
        };
        /** AdminCourierPartyOut */
        AdminCourierPartyOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Phone
             * @description The account's login phone (admins see it in full).
             */
            phone: string | null;
            vehicle_type: components["schemas"]["VehicleType"];
            /** Is Online */
            is_online: boolean;
            /** Latitude */
            latitude: number | null;
            /** Longitude */
            longitude: number | null;
            /** Location At */
            location_at: string | null;
        };
        /** AdminCreateIn */
        AdminCreateIn: {
            /**
             * Email
             * @description The new admin signs in with it.
             */
            email: string;
            /**
             * Phone
             * @description Ethiopian mobile number.
             */
            phone: string;
            /** Full Name */
            full_name: string;
            /**
             * Password
             * @description Initial password, at least 12 characters.
             */
            password: string;
            /**
             * Role Id
             * Format: uuid
             */
            role_id: string;
        };
        /** AdminDeliveryIssueOut */
        AdminDeliveryIssueOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Courier Id
             * Format: uuid
             */
            courier_id: string;
            type: components["schemas"]["DeliveryIssueType"];
            /** Note */
            note: string | null;
            /**
             * Photo Url
             * @description Presigned, valid for photo_url_expires_in seconds.
             */
            photo_url: string | null;
            /** Photo Url Expires In */
            photo_url_expires_in: number | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** AdminFailIn */
        AdminFailIn: {
            /** Reason */
            reason: string;
            /** @description Required when the customer has paid money for the order that is not refunded (422 SETTLEMENT_REQUIRED otherwise). */
            settlement?: components["schemas"]["SettlementIn"] | null;
        };
        /** AdminLoginIn */
        AdminLoginIn: {
            /** Email */
            email: string;
            /** Password */
            password: string;
            /** Device Id */
            device_id?: string | null;
        };
        /**
         * AdminMeOut
         * @description The signed-in admin and what they may do; the admin app hides actions they lack.
         */
        AdminMeOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Email */
            email: string | null;
            /** Full Name */
            full_name: string | null;
            /** @description Null: the admin holds no permissions. */
            role: components["schemas"]["AdminRoleRef"] | null;
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
        };
        /** AdminMerchantPartyOut */
        AdminMerchantPartyOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Phone
             * @description The account's login phone (admins see it in full).
             */
            phone: string | null;
            /**
             * Latitude
             * @description Null if the store has no location yet.
             */
            latitude: number | null;
            /** Longitude */
            longitude: number | null;
        };
        /** AdminOfferOut */
        AdminOfferOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Courier Id
             * Format: uuid
             */
            courier_id: string;
            /** Courier Name */
            courier_name: string;
            status: components["schemas"]["OfferStatus"];
            /** Round */
            round: number;
            /** Distance M */
            distance_m: number;
            /** Radius M */
            radius_m: number;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /** Responded At */
            responded_at: string | null;
            /** Decline Reason */
            decline_reason: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * AdminOrderAction
         * @enum {string}
         */
        AdminOrderAction: "reassign" | "cancel" | "fail" | "unlock_otp";
        /**
         * AdminOrderDetailOut
         * @description Everything an admin needs about one order.
         */
        AdminOrderDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            status: components["schemas"]["OrderStatus"];
            dispatch_status: components["schemas"]["DispatchStatus"];
            /** Courier Id */
            courier_id: string | null;
            /** Needs Attention */
            needs_attention: boolean;
            /** Needs Attention Reason */
            needs_attention_reason: string | null;
            /** Needs Attention At */
            needs_attention_at: string | null;
            /** Cancel Reason */
            cancel_reason: string | null;
            /** Total Santim */
            total_santim: number;
            /**
             * Refund Santim
             * @description What this action refunded, if anything.
             */
            refund_santim?: number | null;
            /** @description How money not refunded on cancel or fail was settled. */
            settlement?: components["schemas"]["SettlementChoice"] | null;
            /** Settlement Reason */
            settlement_reason?: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Merchant Name */
            merchant_name: string;
            /**
             * Customer Id
             * Format: uuid
             */
            customer_id: string;
            /** @description Why it needs attention (null when it does not); needs_attention_reason has the detail, e.g. the delivery issue type. */
            attention: components["schemas"]["AttentionCategory"] | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            customer: components["schemas"]["AdminPartyOut"];
            merchant: components["schemas"]["AdminMerchantPartyOut"];
            courier: components["schemas"]["AdminCourierPartyOut"] | null;
            delivery_address: components["schemas"]["DeliveryAddressOut"];
            /** Distance M */
            distance_m: number;
            /** Items */
            items: components["schemas"]["OrderItemOut"][];
            /** Subtotal Santim */
            subtotal_santim: number;
            /** Delivery Fee Santim */
            delivery_fee_santim: number;
            /** Service Fee Santim */
            service_fee_santim: number;
            /** Discount Santim */
            discount_santim: number;
            /** Commission Santim */
            commission_santim: number;
            /** Courier Earning Santim */
            courier_earning_santim: number;
            /** Merchant Prep Min */
            merchant_prep_min: number;
            /** Delivery Otp Attempts */
            delivery_otp_attempts: number;
            /**
             * History
             * @description Oldest first.
             */
            history: components["schemas"]["AdminStatusChangeOut"][];
            payment: components["schemas"]["AdminOrderPaymentOut"];
            /**
             * Offers
             * @description Every courier offer, oldest first.
             */
            offers: components["schemas"]["AdminOfferOut"][];
            /**
             * Delivery Issues
             * @description Oldest first.
             */
            delivery_issues: components["schemas"]["AdminDeliveryIssueOut"][];
            /**
             * Allowed Actions
             * @description What an admin may do now; the endpoints still check it.
             */
            allowed_actions: components["schemas"]["AdminOrderAction"][];
        };
        /** AdminOrderOut */
        AdminOrderOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            status: components["schemas"]["OrderStatus"];
            dispatch_status: components["schemas"]["DispatchStatus"];
            /** Courier Id */
            courier_id: string | null;
            /** Needs Attention */
            needs_attention: boolean;
            /** Needs Attention Reason */
            needs_attention_reason: string | null;
            /** Needs Attention At */
            needs_attention_at: string | null;
            /** Cancel Reason */
            cancel_reason: string | null;
            /** Total Santim */
            total_santim: number;
            /**
             * Refund Santim
             * @description What this action refunded, if anything.
             */
            refund_santim?: number | null;
            /** @description How money not refunded on cancel or fail was settled. */
            settlement?: components["schemas"]["SettlementChoice"] | null;
            /** Settlement Reason */
            settlement_reason?: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** AdminOrderPaymentOut */
        AdminOrderPaymentOut: {
            method: components["schemas"]["PaymentMethod"];
            /** Checkout Total Santim */
            checkout_total_santim: number;
            /**
             * Attempts
             * @description Oldest first.
             */
            attempts: components["schemas"]["AdminPaymentAttemptOut"][];
            /**
             * Refunds
             * @description Refunds of this order, oldest first.
             */
            refunds: components["schemas"]["AdminRefundOut"][];
            /**
             * Refunded Santim
             * @description Sum of this order's refunds that were not failed.
             */
            refunded_santim: number;
        };
        /**
         * AdminOrderSummaryOut
         * @description An order in the admin list.
         */
        AdminOrderSummaryOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            status: components["schemas"]["OrderStatus"];
            dispatch_status: components["schemas"]["DispatchStatus"];
            /** Courier Id */
            courier_id: string | null;
            /** Needs Attention */
            needs_attention: boolean;
            /** Needs Attention Reason */
            needs_attention_reason: string | null;
            /** Needs Attention At */
            needs_attention_at: string | null;
            /** Cancel Reason */
            cancel_reason: string | null;
            /** Total Santim */
            total_santim: number;
            /**
             * Refund Santim
             * @description What this action refunded, if anything.
             */
            refund_santim?: number | null;
            /** @description How money not refunded on cancel or fail was settled. */
            settlement?: components["schemas"]["SettlementChoice"] | null;
            /** Settlement Reason */
            settlement_reason?: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Merchant Name */
            merchant_name: string;
            /**
             * Customer Id
             * Format: uuid
             */
            customer_id: string;
            /** @description Why it needs attention (null when it does not); needs_attention_reason has the detail, e.g. the delivery issue type. */
            attention: components["schemas"]["AttentionCategory"] | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** AdminParcelCourierOut */
        AdminParcelCourierOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Phone */
            phone: string | null;
            vehicle_type: components["schemas"]["VehicleType"];
        };
        /** AdminParcelDetailOut */
        AdminParcelDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AS-4F7KQ
             */
            short_code: string;
            status: components["schemas"]["ParcelStatus"];
            size: components["schemas"]["ParcelSize"];
            pickup: components["schemas"]["ParcelLocationOut"];
            dropoff: components["schemas"]["ParcelDropoffOut"];
            /** Description */
            description: string;
            /** Declared Value Santim */
            declared_value_santim: number;
            /** Photo Keys */
            photo_keys: string[];
            /**
             * Prohibited Items Confirmed At
             * Format: date-time
             */
            prohibited_items_confirmed_at: string;
            /** Distance M */
            distance_m: number;
            /** Base Fee Santim */
            base_fee_santim: number;
            /** Distance Fee Santim */
            distance_fee_santim: number;
            /** Total Santim */
            total_santim: number;
            /** Settings Version */
            settings_version: number;
            /** Cancel Reason */
            cancel_reason: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Pickup Code
             * @description Give it to the courier at pickup; shown from payment until pickup.
             */
            pickup_code?: string | null;
            /**
             * Return Code
             * @description While the parcel comes back: give it to the courier to take it back.
             */
            return_code?: string | null;
            /**
             * Test Delivery Code
             * @description Test servers only (OTP_SHOW_CODE): the recipient's delivery code, from pickup until delivery, since test servers send no real SMS. Always null in production.
             */
            test_delivery_code?: string | null;
            /**
             * Cancellation Fee Santim
             * @description Kept for the courier after a late cancel or a refusal.
             */
            cancellation_fee_santim?: number | null;
            refusal_reason?: components["schemas"]["RefusalReason"] | null;
            /**
             * History
             * @description Status changes, oldest first.
             */
            history: components["schemas"]["ParcelStatusChangeOut"][];
            /**
             * Sender User Id
             * Format: uuid
             */
            sender_user_id: string;
            /** Recipient User Id */
            recipient_user_id: string | null;
            /** Courier Id */
            courier_id: string | null;
            courier: components["schemas"]["AdminParcelCourierOut"] | null;
            /** Courier Earning Santim */
            courier_earning_santim: number;
            /** Commission Santim */
            commission_santim: number;
            /** Needs Attention */
            needs_attention: boolean;
            attention: components["schemas"]["ParcelAttention"] | null;
            /** Needs Attention Reason */
            needs_attention_reason: string | null;
            /** Needs Attention At */
            needs_attention_at: string | null;
            /** Pickup Code Attempts */
            pickup_code_attempts: number;
            /** Delivery Code Attempts */
            delivery_code_attempts: number;
            /** Pickup Photo Key */
            pickup_photo_key: string | null;
            /** Refusal Photo Key */
            refusal_photo_key: string | null;
            /**
             * Photo Urls
             * @description The sender's photos, presigned.
             */
            photo_urls: string[];
            /**
             * Pickup Photo Url
             * @description The courier's photo at pickup, presigned.
             */
            pickup_photo_url: string | null;
            /**
             * Refusal Photo Url
             * @description The courier's photo of a refusal.
             */
            refusal_photo_url: string | null;
            /**
             * Photo Url Expires In
             * @description Seconds the photo URLs stay valid.
             */
            photo_url_expires_in: number;
            /**
             * Return Fee Santim
             * @description Recorded, not charged in the MVP.
             */
            return_fee_santim: number | null;
            /** Waits */
            waits: components["schemas"]["ParcelWaitOut"][];
            /**
             * Wait Fee Total Santim
             * @description Sum of the waits' fees; not charged.
             */
            wait_fee_total_santim: number;
            /** Issues */
            issues: components["schemas"]["AdminParcelIssueOut"][];
            settlement: components["schemas"]["ParcelSettlementChoice"] | null;
            /** Settlement Reason */
            settlement_reason: string | null;
            /**
             * Paid Santim
             * @description What the sender's successful payment brought in.
             */
            paid_santim: number;
            /**
             * Refunded Santim
             * @description Refunds that did not fail.
             */
            refunded_santim: number;
            /**
             * Refundable Santim
             * @description The most a refund can be: paid minus every refund, failed ones too (they are still owed).
             */
            refundable_santim: number;
            /** Refunds */
            refunds: components["schemas"]["AdminParcelRefundOut"][];
            /**
             * Allowed Actions
             * @description What an admin with orders.manage may do now.
             */
            allowed_actions: components["schemas"]["ParcelAdminAction"][];
        };
        /**
         * AdminParcelFailIn
         * @description Fail a parcel. Like FX6 for orders: a paid parcel failed without a full refund needs a
         *     ``settlement`` (422 ``SETTLEMENT_REQUIRED``, checked before any refund is sent).
         */
        AdminParcelFailIn: {
            /**
             * Reason
             * @description Why; kept in the history and the audit log.
             */
            reason: string;
            /**
             * @description full (default): refund what was paid and not yet refunded, and pay a courier who had picked it up; partial: refund amount_santim; none: refund nothing.
             * @default full
             */
            refund: components["schemas"]["RefundChoice"];
            /**
             * Amount Santim
             * @description With refund=partial: up to what is still refundable.
             */
            amount_santim?: number | null;
            /** @description Required when a paid parcel is not refunded in full. */
            settlement?: components["schemas"]["ParcelSettlementIn"] | null;
        };
        /** AdminParcelIssueOut */
        AdminParcelIssueOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Parcel Id
             * Format: uuid
             */
            parcel_id: string;
            type: components["schemas"]["ParcelIssueType"];
            /** Note */
            note: string | null;
            /** Photo Key */
            photo_key: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Photo Url
             * @description Presigned, valid for PHOTO_URL_EXPIRES_SECONDS.
             */
            photo_url: string | null;
        };
        /** AdminParcelReasonIn */
        AdminParcelReasonIn: {
            /**
             * Reason
             * @description Why; kept in the history and the audit log.
             */
            reason: string;
        };
        /** AdminParcelReassignIn */
        AdminParcelReassignIn: {
            /**
             * Courier Id
             * @description Assign this approved, online, free courier; null to search automatically.
             */
            courier_id: string | null;
            /**
             * Reason
             * @description Why; kept in the audit log.
             */
            reason: string;
        };
        /**
         * AdminParcelRefundIn
         * @description A goodwill refund to the sender, funded by the platform: the courier keeps its earning.
         */
        AdminParcelRefundIn: {
            /**
             * Amount Santim
             * @description Null: everything still refundable.
             */
            amount_santim?: number | null;
            /**
             * Reason
             * @description Why; kept on the refund and in the audit log.
             */
            reason: string;
        };
        /** AdminParcelRefundOut */
        AdminParcelRefundOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Amount Santim */
            amount_santim: number;
            status: components["schemas"]["RefundStatus"];
            /** Reason */
            reason: string;
            /** Provider Reference */
            provider_reference: string | null;
            /** Failure Reason */
            failure_reason: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** AdminParcelSummaryOut */
        AdminParcelSummaryOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AS-4F7KQ
             */
            short_code: string;
            status: components["schemas"]["ParcelStatus"];
            size: components["schemas"]["ParcelSize"];
            /** Pickup Address Text */
            pickup_address_text: string;
            /** Dropoff Address Text */
            dropoff_address_text: string;
            /** Recipient Name */
            recipient_name: string;
            /** Total Santim */
            total_santim: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Sender User Id
             * Format: uuid
             */
            sender_user_id: string;
            /** Recipient User Id */
            recipient_user_id: string | null;
            /** Recipient Phone */
            recipient_phone: string;
            /** Distance M */
            distance_m: number;
            /** Courier Earning Santim */
            courier_earning_santim: number;
            /** Commission Santim */
            commission_santim: number;
            /** Settings Version */
            settings_version: number;
            /** Courier Id */
            courier_id: string | null;
            /**
             * Needs Attention
             * @description Flagged, or still without a courier after NO_COURIER_ATTENTION_MIN minutes.
             */
            needs_attention: boolean;
            /** @description What kind of attention; null if none. */
            attention: components["schemas"]["ParcelAttention"] | null;
            /**
             * Needs Attention Reason
             * @description The flag's reason (ParcelAttentionReason or an issue type).
             */
            needs_attention_reason: string | null;
            /**
             * Needs Attention At
             * @description Since when: the flag's time, or when the search for a courier started.
             */
            needs_attention_at: string | null;
        };
        /** AdminPartyOut */
        AdminPartyOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Phone
             * @description The account's login phone (admins see it in full).
             */
            phone: string | null;
        };
        /**
         * AdminPaymentAttemptOut
         * @description One payment attempt of the order's checkout (shared by its other orders).
         */
        AdminPaymentAttemptOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            provider: components["schemas"]["PaymentProviderName"];
            status: components["schemas"]["PaymentStatus"];
            /** Tx Ref */
            tx_ref: string;
            /** Provider Reference */
            provider_reference: string | null;
            /**
             * Amount Santim
             * @description The whole checkout's amount, not only this order.
             */
            amount_santim: number;
            /** Paid At */
            paid_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** AdminPaymentOut */
        AdminPaymentOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Checkout Group Id
             * Format: uuid
             */
            checkout_group_id: string;
            /**
             * Customer Id
             * Format: uuid
             */
            customer_id: string;
            /** Customer Name */
            customer_name: string | null;
            /**
             * Order Short Codes
             * @description The checkout's orders.
             */
            order_short_codes: string[];
            provider: components["schemas"]["PaymentProviderName"];
            status: components["schemas"]["PaymentStatus"];
            /** Tx Ref */
            tx_ref: string;
            /** Provider Reference */
            provider_reference: string | null;
            /** Amount Santim */
            amount_santim: number;
            /**
             * Refunded Santim
             * @description Refunds that did not fail.
             */
            refunded_santim: number;
            /** Amount Mismatch */
            amount_mismatch: boolean;
            /** Failure Reason */
            failure_reason: string | null;
            /** Paid At */
            paid_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** AdminRefundOut */
        AdminRefundOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Amount Santim */
            amount_santim: number;
            /** Reason */
            reason: string;
            status: components["schemas"]["RefundStatus"];
            /** Provider Reference */
            provider_reference: string | null;
            /** Failure Reason */
            failure_reason: string | null;
            /** Processed At */
            processed_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** AdminRoleAssignIn */
        AdminRoleAssignIn: {
            /**
             * Role Id
             * Format: uuid
             */
            role_id: string;
        };
        /** AdminRoleOut */
        AdminRoleOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Name
             * @example operations
             */
            name: string;
            /** Description */
            description: string;
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
            /**
             * Is System
             * @description Seeded with the platform; cannot be removed.
             */
            is_system: boolean;
            /**
             * Admin Count
             * @description Admins holding this role, active or not.
             */
            admin_count: number;
        };
        /** AdminRoleRef */
        AdminRoleRef: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
        };
        /**
         * AdminSort
         * @enum {string}
         */
        AdminSort: "created_at" | "-created_at" | "full_name" | "-full_name" | "email" | "-email" | "-last_login_at";
        /** AdminStatusChangeOut */
        AdminStatusChangeOut: {
            /** @description Null for the order's creation. */
            from_status: components["schemas"]["OrderStatus"] | null;
            to_status: components["schemas"]["OrderStatus"];
            actor_role: components["schemas"]["ActorRole"];
            /**
             * Actor User Id
             * @description Null for the system.
             */
            actor_user_id: string | null;
            /** Reason */
            reason: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** AdminUnlockOtpIn */
        AdminUnlockOtpIn: {
            /**
             * Reason
             * @description Why the code is unlocked; kept in the audit log.
             */
            reason: string;
        };
        /** AdminUserOut */
        AdminUserOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Email */
            email: string | null;
            /** Phone */
            phone: string | null;
            /** Full Name */
            full_name: string | null;
            /** @description ``suspended``: deactivated, cannot sign in. */
            status: components["schemas"]["UserStatus"];
            role: components["schemas"]["AdminRoleRef"] | null;
            /** Last Login At */
            last_login_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * AttentionCategory
         * @description Why an order is in the admin's attention queue, grouped from ``needs_attention_reason``.
         * @enum {string}
         */
        AttentionCategory: "no_courier" | "delivery_issue" | "otp_locked" | "payment_mismatch" | "other";
        /** AuditActorOut */
        AuditActorOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Full Name */
            full_name: string | null;
            /** Email */
            email: string | null;
        };
        /** AuditLogOut */
        AuditLogOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            actor: components["schemas"]["AuditActorOut"];
            /**
             * Action
             * @example merchant.approve
             */
            action: string;
            /**
             * Entity Type
             * @example merchant
             */
            entity_type: string;
            /**
             * Entity Id
             * Format: uuid
             */
            entity_id: string;
            /** Before */
            before: {
                [key: string]: unknown;
            } | null;
            /** After */
            after: {
                [key: string]: unknown;
            } | null;
            /** Ip */
            ip: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * AuditSort
         * @enum {string}
         */
        AuditSort: "created_at" | "-created_at";
        /** AuthUserOut */
        AuthUserOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Phone
             * @description Null until a Google sign-up verifies a phone.
             */
            phone: string | null;
            /**
             * Phone Verified
             * @description False blocks checkout and courier/merchant submission (PHONE_REQUIRED).
             */
            phone_verified: boolean;
            role: components["schemas"]["UserRole"];
            status: components["schemas"]["UserStatus"];
            /** Full Name */
            full_name: string | null;
        };
        /** AvailabilityIn */
        AvailabilityIn: {
            /** Is Available */
            is_available?: boolean | null;
            /**
             * Stock Qty
             * @description Null stops stock tracking.
             */
            stock_qty?: number | null;
        };
        /** BulkAvailabilityIn */
        BulkAvailabilityIn: {
            /** Product Ids */
            product_ids: string[];
            /** Is Available */
            is_available: boolean;
        };
        /** BulkAvailabilityOut */
        BulkAvailabilityOut: {
            /** Product Ids */
            product_ids: string[];
            /** Is Available */
            is_available: boolean;
        };
        /** CancelIn */
        CancelIn: {
            /**
             * Reason
             * @description Why the customer cancels; shown to the merchant.
             */
            reason: string;
        };
        /** CancellationRowOut */
        CancellationRowOut: {
            /** @description cancelled, rejected or failed. */
            status: components["schemas"]["OrderStatus"];
            /** @description Who ended the order. */
            actor_role: components["schemas"]["ActorRole"];
            /**
             * Reason Code
             * @description The code (e.g. OUT_OF_STOCK, PAYMENT_TIMEOUT); null for a reason written in words by a customer or an admin.
             */
            reason_code: string | null;
            /**
             * Paid
             * @description Whether the customer had paid.
             */
            paid: boolean;
            /** Orders */
            orders: number;
            /**
             * Total Santim
             * @description Order totals affected.
             */
            total_santim: number;
        };
        /** CancellationsReportOut */
        CancellationsReportOut: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            /**
             * Rows
             * @description Most orders first.
             */
            rows: components["schemas"]["CancellationRowOut"][];
            /** Total Orders */
            total_orders: number;
        };
        /**
         * CartItemAddIn
         * @description No price is accepted: the server prices every line from the catalog.
         */
        CartItemAddIn: {
            /**
             * Product Id
             * Format: uuid
             */
            product_id: string;
            /**
             * Quantity
             * @default 1
             */
            quantity: number;
            /**
             * Option Ids
             * @description Chosen option ids; order does not matter.
             */
            option_ids?: string[];
            /**
             * Note
             * @description For the merchant, e.g. 'no onions'.
             */
            note?: string | null;
        };
        /** CartItemOut */
        CartItemOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Product Id
             * Format: uuid
             */
            product_id: string;
            /** Product Name */
            product_name: string;
            /** Image Url */
            image_url: string | null;
            /**
             * @description Icon to show when the product has no photo.
             * @default item-default
             */
            icon_key: components["schemas"]["IconKey"];
            /** Quantity */
            quantity: number;
            /** Note */
            note: string | null;
            /**
             * Options
             * @description The chosen options that still exist.
             */
            options: components["schemas"]["CartOptionOut"][];
            /**
             * Unit Price Santim
             * @description Current unit price: product plus options.
             */
            unit_price_santim: number;
            /**
             * Unit Price Snapshot Santim
             * @description Unit price when last saved.
             */
            unit_price_snapshot_santim: number;
            /**
             * Line Total Santim
             * @description unit_price_santim times quantity.
             */
            line_total_santim: number;
            /** Problems */
            problems: components["schemas"]["CartItemProblemOut"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * CartItemProblemOut
         * @description Why a line cannot be ordered as it is. Fields other than ``code`` depend on the code.
         */
        CartItemProblemOut: {
            code: components["schemas"]["CartProblemCode"];
            /**
             * Old Unit Price Santim
             * @description PRICE_CHANGED: the unit price when the line was last saved.
             */
            old_unit_price_santim?: number | null;
            /**
             * New Unit Price Santim
             * @description PRICE_CHANGED: the unit price now.
             */
            new_unit_price_santim?: number | null;
            /**
             * Available Qty
             * @description OUT_OF_STOCK: units in stock.
             */
            available_qty?: number | null;
            /**
             * Option Ids
             * @description OPTION_INVALID: chosen options that are gone or unavailable.
             */
            option_ids?: string[] | null;
            /**
             * Group Ids
             * @description OPTION_INVALID: option groups whose min/max selection is not met.
             */
            group_ids?: string[] | null;
        };
        /**
         * CartItemUpdateIn
         * @description Only the fields sent change. ``option_ids`` replaces the whole selection.
         */
        CartItemUpdateIn: {
            /** Quantity */
            quantity?: number | null;
            /** Option Ids */
            option_ids?: string[] | null;
            /**
             * Note
             * @description Send null to remove it.
             */
            note?: string | null;
        };
        /** CartMerchantOut */
        CartMerchantOut: {
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Name */
            name: string;
            /** Slug */
            slug: string | null;
            /** Logo Url */
            logo_url: string | null;
            /** Is Open Now */
            is_open_now: boolean;
            /**
             * Subtotal Santim
             * @description Sum of line totals at current prices, leaving out lines with PRODUCT_UNAVAILABLE, OUT_OF_STOCK or OPTION_INVALID.
             */
            subtotal_santim: number;
            /** Items */
            items: components["schemas"]["CartItemOut"][];
        };
        /** CartOptionOut */
        CartOptionOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Group Id
             * Format: uuid
             */
            group_id: string;
            /** Name */
            name: string;
            /** Price Delta Santim */
            price_delta_santim: number;
        };
        /** CartOut */
        CartOut: {
            /**
             * Merchants
             * @description In the order they were first added.
             */
            merchants: components["schemas"]["CartMerchantOut"][];
            /** Max Merchants */
            max_merchants: number;
            /**
             * Item Count
             * @description Sum of quantities.
             */
            item_count: number;
            /**
             * Subtotal Santim
             * @description Sum of the merchant subtotals.
             */
            subtotal_santim: number;
            /** Has Problems */
            has_problems: boolean;
        };
        /**
         * CartProblemCode
         * @enum {string}
         */
        CartProblemCode: "PRODUCT_UNAVAILABLE" | "PRICE_CHANGED" | "MERCHANT_CLOSED" | "OUT_OF_STOCK" | "OPTION_INVALID";
        /** CategoryAdminOut */
        CategoryAdminOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Parent Id */
            parent_id: string | null;
            /** Name En */
            name_en: string;
            /** Name Am */
            name_am: string;
            /** Name Om */
            name_om: string;
            /** Slug */
            slug: string;
            merchant_category: components["schemas"]["MerchantCategory"];
            /** Is Active */
            is_active: boolean;
            /** Sort Order */
            sort_order: number;
            icon_key: components["schemas"]["IconKey"] | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** CategoryCreateIn */
        CategoryCreateIn: {
            /**
             * Parent Id
             * @description Null for a root; the parent must have the same merchant_category.
             */
            parent_id?: string | null;
            /** Name En */
            name_en: string;
            /** Name Am */
            name_am: string;
            /** Name Om */
            name_om: string;
            /**
             * Slug
             * @example burgers
             */
            slug: string;
            /** @description Fixed after creation. */
            merchant_category: components["schemas"]["MerchantCategory"];
            /**
             * Is Active
             * @default true
             */
            is_active: boolean;
            /**
             * Sort Order
             * @description Lower comes first.
             * @default 0
             */
            sort_order: number;
            /** @description An active category always has one: left out, it is picked from the names; null is refused (CATEGORY_ICON_REQUIRED). */
            icon_key?: components["schemas"]["IconKey"] | null;
        };
        /** CategoryReorderIn */
        CategoryReorderIn: {
            merchant_category: components["schemas"]["MerchantCategory"];
            /**
             * Parent Id
             * @description The siblings' parent; null for the roots.
             */
            parent_id: string | null;
            /**
             * Ordered Ids
             * @description Every category under this parent, in the new order.
             */
            ordered_ids: string[];
        };
        /** CategoryTreeListOut */
        CategoryTreeListOut: {
            /**
             * Items
             * @description Active root categories by sort_order, each with its active subcategories.
             */
            items: components["schemas"]["CategoryTreeOut"][];
        };
        /** CategoryTreeOut */
        CategoryTreeOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Slug */
            slug: string;
            /** Name En */
            name_en: string;
            /** Name Am */
            name_am: string;
            /** Name Om */
            name_om: string;
            merchant_category: components["schemas"]["MerchantCategory"];
            /** Sort Order */
            sort_order: number;
            icon_key: components["schemas"]["IconKey"];
            /** Children */
            children: components["schemas"]["CategoryTreeOut"][];
        };
        /** CategoryUpdateIn */
        CategoryUpdateIn: {
            /**
             * Parent Id
             * @description Send null to make it a root.
             */
            parent_id?: string | null;
            /** Name En */
            name_en?: string | null;
            /** Name Am */
            name_am?: string | null;
            /** Name Om */
            name_om?: string | null;
            /** Slug */
            slug?: string | null;
            /** Is Active */
            is_active?: boolean | null;
            /** Sort Order */
            sort_order?: number | null;
            /** @description Null only for an inactive category (CATEGORY_ICON_REQUIRED). */
            icon_key?: components["schemas"]["IconKey"] | null;
        };
        /**
         * CheckoutGroupStatus
         * @enum {string}
         */
        CheckoutGroupStatus: "pending_payment" | "paid" | "cancelled";
        /**
         * CommissionIn
         * @description This merchant's own commission, instead of the platform's.
         */
        CommissionIn: {
            /**
             * Commission Rate Bps
             * @description Basis points (1000 = 10 %); null to use the platform default again. Applies to orders placed from now on.
             */
            commission_rate_bps: number | null;
        };
        /** CommissionReportOut */
        CommissionReportOut: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            /**
             * Rows
             * @description Largest commission first.
             */
            rows: components["schemas"]["CommissionRowOut"][];
            /** @description merchant_id is the nil UUID. */
            totals: components["schemas"]["CommissionRowOut"];
        };
        /** CommissionRowOut */
        CommissionRowOut: {
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Merchant Name */
            merchant_name: string;
            /**
             * Orders
             * @description Orders whose commission was booked in the period.
             */
            orders: number;
            /**
             * Gmv Santim
             * @description Their item subtotal.
             */
            gmv_santim: number;
            /** Commission Santim */
            commission_santim: number;
            /**
             * Effective Rate Bps
             * @description commission / gmv in basis points.
             */
            effective_rate_bps: number;
        };
        /** ComplaintAssignIn */
        ComplaintAssignIn: {
            /**
             * Admin Id
             * @description The admin to assign; omitted, the caller takes it.
             */
            admin_id?: string | null;
        };
        /**
         * ComplaintCategory
         * @enum {string}
         */
        ComplaintCategory: "late_delivery" | "missing_or_wrong_items" | "quality" | "payment" | "payout" | "behaviour" | "app_problem" | "other";
        /** ComplaintCreateIn */
        ComplaintCreateIn: {
            /**
             * Order Id
             * @description An order the caller is party to (customer, merchant, courier).
             */
            order_id?: string | null;
            category: components["schemas"]["ComplaintCategory"];
            /** Description */
            description: string;
        };
        /** ComplaintDetailOut */
        ComplaintDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Created By User Id
             * Format: uuid
             */
            created_by_user_id: string;
            created_by_role: components["schemas"]["ComplaintPartyRole"];
            /** Order Id */
            order_id: string | null;
            category: components["schemas"]["ComplaintCategory"];
            /** Description */
            description: string;
            status: components["schemas"]["ComplaintStatus"];
            /** Assigned Admin Id */
            assigned_admin_id: string | null;
            /** Resolution Note */
            resolution_note: string | null;
            /** Closed At */
            closed_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Events
             * @description Oldest first.
             */
            events: components["schemas"]["ComplaintEventOut"][];
        };
        /** ComplaintEventOut */
        ComplaintEventOut: {
            event_type: components["schemas"]["ComplaintEventType"];
            actor_role: components["schemas"]["ComplaintPartyRole"];
            /**
             * Actor User Id
             * @description Who acted; shown to admins only.
             */
            actor_user_id?: string | null;
            from_status: components["schemas"]["ComplaintStatus"] | null;
            to_status: components["schemas"]["ComplaintStatus"] | null;
            /** Assigned Admin Id */
            assigned_admin_id: string | null;
            /** Note */
            note: string | null;
            /**
             * Order Id
             * @description order_linked: the order linked (null when unlinked).
             */
            order_id?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * ComplaintEventType
         * @enum {string}
         */
        ComplaintEventType: "created" | "assigned" | "status_changed" | "note_added" | "order_linked";
        /** ComplaintLinkOrderIn */
        ComplaintLinkOrderIn: {
            /**
             * Order Id
             * @description The order to link; null to unlink.
             */
            order_id: string | null;
        };
        /** ComplaintNoteIn */
        ComplaintNoteIn: {
            /**
             * Note
             * @description An internal note; the filer never sees it.
             */
            note: string;
        };
        /** ComplaintOut */
        ComplaintOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Created By User Id
             * Format: uuid
             */
            created_by_user_id: string;
            created_by_role: components["schemas"]["ComplaintPartyRole"];
            /** Order Id */
            order_id: string | null;
            category: components["schemas"]["ComplaintCategory"];
            /** Description */
            description: string;
            status: components["schemas"]["ComplaintStatus"];
            /** Assigned Admin Id */
            assigned_admin_id: string | null;
            /** Resolution Note */
            resolution_note: string | null;
            /** Closed At */
            closed_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * ComplaintPartyRole
         * @description Who filed a complaint, or acted on it. Merchant owners and staff are both ``merchant``.
         * @enum {string}
         */
        ComplaintPartyRole: "customer" | "merchant" | "courier" | "admin";
        /**
         * ComplaintStatus
         * @enum {string}
         */
        ComplaintStatus: "open" | "in_progress" | "resolved" | "rejected";
        /** ComplaintStatusIn */
        ComplaintStatusIn: {
            status: components["schemas"]["ComplaintStatus"];
            /**
             * Resolution Note
             * @description Required for resolved and rejected; shown to the filer.
             */
            resolution_note?: string | null;
        };
        /** ConfirmIn */
        ConfirmIn: {
            /** Object Key */
            object_key: string;
        };
        /** CourierAdminOut */
        CourierAdminOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Full Name */
            full_name: string;
            /** National Id Number */
            national_id_number: string | null;
            vehicle_type: components["schemas"]["VehicleType"];
            /** Plate Number */
            plate_number: string | null;
            status: components["schemas"]["CourierStatus"];
            /** Rejection Reason */
            rejection_reason: string | null;
            /** Is Online */
            is_online: boolean;
            /**
             * Rating Avg
             * @description Null until the first rating.
             */
            rating_avg: number | null;
            /** Rating Count */
            rating_count: number;
            /**
             * Required Documents
             * @description Document types needed to submit with the current vehicle type.
             */
            required_documents: components["schemas"]["CourierDocumentType"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * User Id
             * Format: uuid
             */
            user_id: string;
            /**
             * Phone
             * @description The courier's login phone.
             */
            phone: string | null;
            /** Current Order Count */
            current_order_count: number;
            /** Last Location At */
            last_location_at: string | null;
            /** Documents */
            documents: components["schemas"]["app__modules__couriers__schemas__AdminDocumentOut"][];
        };
        /** CourierBonusIn */
        CourierBonusIn: {
            /**
             * Amount Santim
             * @description At most ETB 10,000.
             */
            amount_santim: number;
            /**
             * Reason
             * @description Shown to the courier.
             * @example Top courier of the week
             */
            reason: string;
        };
        /**
         * CourierBonusOut
         * @description A bonus as the courier sees it.
         */
        CourierBonusOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Amount Santim */
            amount_santim: number;
            /** Reason */
            reason: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** CourierCreateIn */
        CourierCreateIn: {
            /**
             * National Id Number
             * @description Required to submit. Send null to remove it.
             */
            national_id_number?: string | null;
            /**
             * Plate Number
             * @description Motorbike, bajaj and car only (422 PLATE_NUMBER_NOT_ALLOWED otherwise); required for them to submit. Stored in upper case. Changing to a vehicle without plates clears it.
             */
            plate_number?: string | null;
            /** Full Name */
            full_name: string;
            vehicle_type: components["schemas"]["VehicleType"];
        };
        /**
         * CourierDocumentStatus
         * @enum {string}
         */
        CourierDocumentStatus: "pending" | "verified";
        /**
         * CourierDocumentType
         * @enum {string}
         */
        CourierDocumentType: "id_card" | "driving_license" | "vehicle_registration" | "photo" | "vehicle_photo";
        /** CourierEarningsOut */
        CourierEarningsOut: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            /**
             * Days
             * @description Every day of the range, oldest first.
             */
            days: components["schemas"]["EarningsDayOut"][];
            totals: components["schemas"]["EarningsTotalsOut"];
            /**
             * Pending Payout Santim
             * @description Earned and not yet paid out, at the time of the request.
             */
            pending_payout_santim: number;
            /**
             * Requested Payout Santim
             * @description Part of pending_payout_santim in payouts requested or being sent.
             */
            requested_payout_santim: number;
            /**
             * Courier Id
             * Format: uuid
             */
            courier_id: string;
        };
        /** CourierOut */
        CourierOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Full Name */
            full_name: string;
            /** National Id Number */
            national_id_number: string | null;
            vehicle_type: components["schemas"]["VehicleType"];
            /** Plate Number */
            plate_number: string | null;
            status: components["schemas"]["CourierStatus"];
            /** Rejection Reason */
            rejection_reason: string | null;
            /** Is Online */
            is_online: boolean;
            /**
             * Rating Avg
             * @description Null until the first rating.
             */
            rating_avg: number | null;
            /** Rating Count */
            rating_count: number;
            /**
             * Required Documents
             * @description Document types needed to submit with the current vehicle type.
             */
            required_documents: components["schemas"]["CourierDocumentType"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Documents */
            documents: components["schemas"]["app__modules__couriers__schemas__DocumentOut"][];
        };
        /**
         * CourierParcelEarningOut
         * @description One credit of a courier for a parcel: its earning or a cancellation fee.
         */
        CourierParcelEarningOut: {
            /**
             * Id
             * Format: uuid
             * @description The ledger entry.
             */
            id: string;
            /**
             * Parcel Id
             * Format: uuid
             */
            parcel_id: string;
            /** Short Code */
            short_code: string;
            kind: components["schemas"]["ParcelEarningKind"];
            /** @description The parcel's status now. */
            outcome: components["schemas"]["ParcelStatus"];
            size: components["schemas"]["ParcelSize"];
            /** Amount Santim */
            amount_santim: number;
            /**
             * Earned At
             * Format: date-time
             */
            earned_at: string;
        };
        /**
         * CourierParcelOut
         * @description The courier's parcel: full addresses, names and phones (shown after accepting).
         */
        CourierParcelOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Short Code */
            short_code: string;
            status: components["schemas"]["ParcelStatus"];
            current_step: components["schemas"]["CourierStep"];
            size: components["schemas"]["ParcelSize"];
            /** Description */
            description: string;
            pickup: components["schemas"]["ParcelLocationOut"];
            dropoff: components["schemas"]["ParcelDropoffOut"];
            /** Distance M */
            distance_m: number;
            /** Courier Earning Santim */
            courier_earning_santim: number;
            /** Pickup Code Attempts Left */
            pickup_code_attempts_left: number;
            /** Delivery Code Attempts Left */
            delivery_code_attempts_left: number;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Wait Started At
             * @description When the courier arrived at the current stop (its wait), null while driving.
             */
            wait_started_at: string | null;
            /**
             * Free Wait Min
             * @description Minutes of waiting that are free.
             */
            free_wait_min: number;
            /**
             * Declared Value Santim
             * @description What the sender says the item is worth.
             */
            declared_value_santim: number;
            /**
             * Photo Urls
             * @description The sender's photos of the item, presigned (valid photo_url_expires_in seconds), for comparing at pickup.
             */
            photo_urls?: string[];
            /**
             * Photo Url Expires In
             * @description Seconds the photo URLs stay valid.
             * @default 0
             */
            photo_url_expires_in: number;
        };
        /**
         * CourierPayoutOut
         * @description A payout as the courier it is for sees it.
         */
        CourierPayoutOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Amount Santim */
            amount_santim: number;
            /**
             * Period Start
             * Format: date
             */
            period_start: string;
            /**
             * Period End
             * Format: date
             */
            period_end: string;
            status: components["schemas"]["PayoutStatus"];
            method: components["schemas"]["PayoutMethod"] | null;
            /**
             * Reference
             * @description The transfer's reference, once paid.
             */
            reference: string | null;
            /** Paid At */
            paid_at: string | null;
            kind: components["schemas"]["PayoutKind"];
            /**
             * Fee Santim
             * @description Taken out of amount_santim.
             */
            fee_santim: number;
            /**
             * Sent To
             * @description The account it goes to, number masked. Null for older payouts.
             */
            sent_to: string | null;
            /** Failed At */
            failed_at: string | null;
            /** Cancelled At */
            cancelled_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** CourierPerformanceOut */
        CourierPerformanceOut: {
            /**
             * Courier Id
             * Format: uuid
             */
            courier_id: string;
            /** Courier Name */
            courier_name: string;
            /**
             * Offers
             * @description Offers made to the courier in the period.
             */
            offers: number;
            /** Offers Accepted */
            offers_accepted: number;
            /** Offers Declined */
            offers_declined: number;
            /** Offers Expired */
            offers_expired: number;
            /** Delivered Orders */
            delivered_orders: number;
            /** Failed Orders */
            failed_orders: number;
            /**
             * Earnings Santim
             * @description courier_earning of delivered orders.
             */
            earnings_santim: number;
            /**
             * Average Delivery Minutes
             * @description Pickup to delivery, delivered orders only.
             */
            average_delivery_minutes: number | null;
        };
        /** CourierShiftOut */
        CourierShiftOut: {
            status: components["schemas"]["CourierStatus"];
            /** Is Online */
            is_online: boolean;
            /** Last Location At */
            last_location_at: string | null;
            /**
             * Dispatchable
             * @description Online with a location from the last 2 minutes: new offers can reach them.
             */
            dispatchable: boolean;
            /**
             * Active Order Id
             * @description The delivery the courier is on, if any.
             */
            active_order_id: string | null;
        };
        /**
         * CourierSort
         * @enum {string}
         */
        CourierSort: "updated_at" | "-updated_at" | "created_at" | "-created_at" | "full_name" | "-full_name";
        /**
         * CourierStatus
         * @enum {string}
         */
        CourierStatus: "draft" | "submitted" | "approved" | "rejected" | "suspended";
        /**
         * CourierStep
         * @enum {string}
         */
        CourierStep: "go_to_pickup" | "pick_up" | "go_to_dropoff" | "hand_over" | "return_to_sender" | "contact_support";
        /** CourierSummaryOut */
        CourierSummaryOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * User Id
             * Format: uuid
             */
            user_id: string;
            /** Full Name */
            full_name: string;
            /**
             * Phone
             * @description The courier's login phone.
             */
            phone: string | null;
            vehicle_type: components["schemas"]["VehicleType"];
            /** Plate Number */
            plate_number: string | null;
            status: components["schemas"]["CourierStatus"];
            /** Is Online */
            is_online: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * CourierUpdateIn
         * @description Only the fields sent change.
         */
        CourierUpdateIn: {
            /**
             * National Id Number
             * @description Required to submit. Send null to remove it.
             */
            national_id_number?: string | null;
            /**
             * Plate Number
             * @description Motorbike, bajaj and car only (422 PLATE_NUMBER_NOT_ALLOWED otherwise); required for them to submit. Stored in upper case. Changing to a vehicle without plates clears it.
             */
            plate_number?: string | null;
            /** Full Name */
            full_name?: string | null;
            vehicle_type?: components["schemas"]["VehicleType"] | null;
        };
        /** CouriersReportOut */
        CouriersReportOut: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            /**
             * Rows
             * @description Most deliveries first.
             */
            rows: components["schemas"]["CourierPerformanceOut"][];
        };
        /**
         * CurrentDeliveryOut
         * @description The courier's active order and the step it is at.
         */
        CurrentDeliveryOut: {
            /**
             * Order Id
             * Format: uuid
             */
            order_id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            status: components["schemas"]["OrderStatus"];
            dispatch_status: components["schemas"]["DispatchStatus"];
            merchant: components["schemas"]["DeliveryMerchantOut"];
            drop_off: components["schemas"]["DropOffOut"];
            /**
             * Customer Phone
             * @description The customer's contact phone, once the order is picked up.
             */
            customer_phone: string | null;
            /** Items */
            items: components["schemas"]["DeliveryItemOut"][];
            /** Delivery Distance M */
            delivery_distance_m: number;
            /** Courier Earning Santim */
            courier_earning_santim: number;
            /** Prep Minutes */
            prep_minutes: number;
            /** Arrived At Merchant At */
            arrived_at_merchant_at: string | null;
            /** Arrived At Customer At */
            arrived_at_customer_at: string | null;
            /**
             * Otp Attempts Left
             * @description Wrong delivery codes allowed before the lock.
             */
            otp_attempts_left: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            current_step: components["schemas"]["DeliveryStep"];
        };
        /** CurrentOfferOut */
        CurrentOfferOut: {
            /** @description Null when no offer is waiting for this courier. */
            offer: components["schemas"]["OfferOut"] | null;
        };
        /** CurrentParcelOfferOut */
        CurrentParcelOfferOut: {
            /** @description Null when no parcel offer is waiting for this courier. */
            offer: components["schemas"]["ParcelOfferOut"] | null;
        };
        /** CustomerBalanceOut */
        CustomerBalanceOut: {
            /**
             * Customer Id
             * Format: uuid
             */
            customer_id: string;
            /**
             * Balance Santim
             * @description Paid and neither delivered nor refunded (positive: owed to the customer).
             */
            balance_santim: number;
        };
        /** CustomerDetailOut */
        CustomerDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Phone */
            phone: string | null;
            /** Full Name */
            full_name: string | null;
            /** Email */
            email: string | null;
            status: components["schemas"]["UserStatus"];
            /** Order Count */
            order_count: number;
            /** Last Login At */
            last_login_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            preferred_language: components["schemas"]["Language"];
            /** Phone Verified */
            phone_verified: boolean;
            /** Delivered Count */
            delivered_count: number;
            /** Cancelled Count */
            cancelled_count: number;
            /**
             * Spent Santim
             * @description Total paid for delivered orders.
             */
            spent_santim: number;
            /** Last Order At */
            last_order_at: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * CustomerSort
         * @enum {string}
         */
        CustomerSort: "created_at" | "-created_at" | "full_name" | "-full_name" | "-last_login_at" | "-order_count";
        /** CustomerSummaryOut */
        CustomerSummaryOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Phone */
            phone: string | null;
            /** Full Name */
            full_name: string | null;
            /** Email */
            email: string | null;
            status: components["schemas"]["UserStatus"];
            /** Order Count */
            order_count: number;
            /** Last Login At */
            last_login_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** CustomerSuspendIn */
        CustomerSuspendIn: {
            /**
             * Reason
             * @description Kept in the audit log; not shown to the customer.
             */
            reason: string;
        };
        /** DeclineIn */
        DeclineIn: {
            /** Reason */
            reason: string;
        };
        /** DeliverIn */
        DeliverIn: {
            /**
             * Otp
             * @description The 4-digit code the customer reads out.
             */
            otp: string;
        };
        /** DeliveryAddressOut */
        DeliveryAddressOut: {
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Address Text */
            address_text: string;
            /** Landmark */
            landmark: string | null;
            /** Instructions */
            instructions: string | null;
            /** Contact Phone */
            contact_phone: string;
        };
        /**
         * DeliveryHistoryOut
         * @description A delivery the courier completed, for their earnings screen.
         */
        DeliveryHistoryOut: {
            /**
             * Order Id
             * Format: uuid
             */
            order_id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            /** Merchant Name */
            merchant_name: string;
            /** Drop Off Address Text */
            drop_off_address_text: string;
            /** Delivery Distance M */
            delivery_distance_m: number;
            /** Courier Earning Santim */
            courier_earning_santim: number;
            /**
             * Delivered At
             * Format: date-time
             */
            delivered_at: string;
        };
        /**
         * DeliveryIssueType
         * @enum {string}
         */
        DeliveryIssueType: "CUSTOMER_UNREACHABLE" | "WRONG_LOCATION" | "MERCHANT_NOT_READY" | "ORDER_UNAVAILABLE" | "OTHER";
        /** DeliveryItemOut */
        DeliveryItemOut: {
            /** Product Name */
            product_name: string;
            /** @description The product's icon when the order was placed. */
            icon_key: components["schemas"]["IconKey"];
            /** Quantity */
            quantity: number;
            /**
             * Options
             * @description Chosen option names.
             */
            options: string[];
            /** Note */
            note: string | null;
        };
        /** DeliveryMerchantOut */
        DeliveryMerchantOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Phone */
            phone: string;
            /** Address Text */
            address_text: string;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
        };
        /**
         * DeliveryOut
         * @description An order as its assigned courier sees it.
         */
        DeliveryOut: {
            /**
             * Order Id
             * Format: uuid
             */
            order_id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            status: components["schemas"]["OrderStatus"];
            dispatch_status: components["schemas"]["DispatchStatus"];
            merchant: components["schemas"]["DeliveryMerchantOut"];
            drop_off: components["schemas"]["DropOffOut"];
            /**
             * Customer Phone
             * @description The customer's contact phone, once the order is picked up.
             */
            customer_phone: string | null;
            /** Items */
            items: components["schemas"]["DeliveryItemOut"][];
            /** Delivery Distance M */
            delivery_distance_m: number;
            /** Courier Earning Santim */
            courier_earning_santim: number;
            /** Prep Minutes */
            prep_minutes: number;
            /** Arrived At Merchant At */
            arrived_at_merchant_at: string | null;
            /** Arrived At Customer At */
            arrived_at_customer_at: string | null;
            /**
             * Otp Attempts Left
             * @description Wrong delivery codes allowed before the lock.
             */
            otp_attempts_left: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * DeliveryStep
         * @description What the courier does next on the current delivery.
         * @enum {string}
         */
        DeliveryStep: "go_to_merchant" | "wait_for_order" | "pick_up" | "go_to_customer" | "hand_over" | "contact_support";
        /**
         * DeviceApp
         * @enum {string}
         */
        DeviceApp: "customer" | "courier" | "merchant";
        /**
         * DeviceOut
         * @description The token itself is not echoed back.
         */
        DeviceOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            platform: components["schemas"]["DevicePlatform"];
            app: components["schemas"]["DeviceApp"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * DevicePlatform
         * @enum {string}
         */
        DevicePlatform: "android" | "ios" | "web";
        /** DeviceRegisterIn */
        DeviceRegisterIn: {
            /** Fcm Token */
            fcm_token: string;
            platform: components["schemas"]["DevicePlatform"];
            app: components["schemas"]["DeviceApp"];
        };
        /** DeviceUnregisterIn */
        DeviceUnregisterIn: {
            /** Fcm Token */
            fcm_token: string;
        };
        /**
         * DiscountType
         * @enum {string}
         */
        DiscountType: "percent" | "fixed";
        /**
         * DispatchStatus
         * @description The courier search, which runs alongside the merchant's preparation.
         *
         *     A courier may be assigned (``assigned``, with ``orders.courier_id`` set)
         *     while the order is still ``accepted`` or ``preparing``; ``order.status``
         *     becomes ``courier_assigned`` only when the courier is assigned after the
         *     order is ``ready_for_pickup``. The dispatch module owns these values.
         * @enum {string}
         */
        DispatchStatus: "not_started" | "searching" | "assigned";
        /** DropOffOut */
        DropOffOut: {
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Address Text */
            address_text: string;
            /** Landmark */
            landmark: string | null;
            /** Instructions */
            instructions: string | null;
        };
        /** DropoffDetailsIn */
        DropoffDetailsIn: {
            /** Address Text */
            address_text: string;
            /** Landmark */
            landmark?: string | null;
            /** Instructions */
            instructions?: string | null;
            /** Recipient Name */
            recipient_name: string;
            /**
             * Recipient Phone
             * @description An Ethiopian mobile number, not the sender's own.
             * @example 0911234567
             */
            recipient_phone: string;
            /**
             * Contact Name
             * @description Who meets the courier, if not the recipient.
             */
            contact_name?: string | null;
            /**
             * Contact Phone
             * @description Required with contact_name; defaults to the recipient's.
             */
            contact_phone?: string | null;
        };
        /** EarningsDayOut */
        EarningsDayOut: {
            /**
             * Order Count
             * @description Orders credited (delivered) in the period.
             */
            order_count: number;
            /**
             * Gross Santim
             * @description Merchant: order subtotals. Courier: delivery earnings. Negative entries (none today) would reduce it.
             */
            gross_santim: number;
            /**
             * Commission Santim
             * @description Platform commission charged (merchants only).
             */
            commission_santim: number;
            /**
             * Refunds Santim
             * @description Earnings taken back by refunds (zero or negative).
             */
            refunds_santim: number;
            /** Adjustments Santim */
            adjustments_santim: number;
            /**
             * Net Santim
             * @description gross - commission + refunds + adjustments: what was earned.
             */
            net_santim: number;
            /**
             * Payouts Santim
             * @description Paid out in the period.
             */
            payouts_santim: number;
            /**
             * Parcel Count
             * @description Couriers: parcels credited (delivered, returned or paid on fail).
             * @default 0
             */
            parcel_count: number;
            /**
             * Parcel Santim
             * @description Couriers: what those parcels earned (part of net_santim).
             * @default 0
             */
            parcel_santim: number;
            /**
             * Cancellation Fee Santim
             * @description Couriers: cancellation fees (late sender cancels, refusals), part of net_santim.
             * @default 0
             */
            cancellation_fee_santim: number;
            /**
             * Date
             * Format: date
             * @description Local day (Africa/Addis_Ababa).
             */
            date: string;
        };
        /** EarningsTotalsOut */
        EarningsTotalsOut: {
            /**
             * Order Count
             * @description Orders credited (delivered) in the period.
             */
            order_count: number;
            /**
             * Gross Santim
             * @description Merchant: order subtotals. Courier: delivery earnings. Negative entries (none today) would reduce it.
             */
            gross_santim: number;
            /**
             * Commission Santim
             * @description Platform commission charged (merchants only).
             */
            commission_santim: number;
            /**
             * Refunds Santim
             * @description Earnings taken back by refunds (zero or negative).
             */
            refunds_santim: number;
            /** Adjustments Santim */
            adjustments_santim: number;
            /**
             * Net Santim
             * @description gross - commission + refunds + adjustments: what was earned.
             */
            net_santim: number;
            /**
             * Payouts Santim
             * @description Paid out in the period.
             */
            payouts_santim: number;
            /**
             * Parcel Count
             * @description Couriers: parcels credited (delivered, returned or paid on fail).
             * @default 0
             */
            parcel_count: number;
            /**
             * Parcel Santim
             * @description Couriers: what those parcels earned (part of net_santim).
             * @default 0
             */
            parcel_santim: number;
            /**
             * Cancellation Fee Santim
             * @description Couriers: cancellation fees (late sender cancels, refusals), part of net_santim.
             * @default 0
             */
            cancellation_fee_santim: number;
        };
        /** ErrorBody */
        ErrorBody: {
            /** Code */
            code: string;
            /** Message */
            message: string;
            /** Details */
            details?: {
                [key: string]: unknown;
            };
            /** Request Id */
            request_id: string | null;
        };
        /** ErrorResponse */
        ErrorResponse: {
            error: components["schemas"]["ErrorBody"];
        };
        /** ExportCreateIn */
        ExportCreateIn: {
            report: components["schemas"]["ReportKind"];
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            /** @description sales only; default day. */
            granularity?: components["schemas"]["Granularity"] | null;
            /** @description settlement only; required there. */
            party_type?: components["schemas"]["PayoutPartyType"] | null;
        };
        /** ExportOut */
        ExportOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            report: components["schemas"]["ReportKind"];
            /** Params */
            params: {
                [key: string]: string;
            };
            status: components["schemas"]["ExportStatus"];
            /** Row Count */
            row_count: number | null;
            /** Error */
            error: string | null;
            /**
             * Download Url
             * @description Presigned, set when ready.
             */
            download_url: string | null;
            /** Download Url Expires In */
            download_url_expires_in: number | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Finished At */
            finished_at: string | null;
        };
        /**
         * ExportStatus
         * @enum {string}
         */
        ExportStatus: "pending" | "running" | "ready" | "failed";
        /** FoundPlaceOut */
        FoundPlaceOut: {
            /** Name */
            name: string;
            /**
             * Area
             * @description Where it is, e.g. the zone or neighbourhood.
             */
            area: string | null;
            /** Lat */
            lat: number;
            /** Lng */
            lng: number;
            source: components["schemas"]["PlaceSource"];
            /** @description Landmarks only. */
            category: components["schemas"]["LandmarkCategory"] | null;
            /**
             * In Zone
             * @description False: outside every active delivery zone.
             */
            in_zone: boolean;
        };
        /** FundsCheckOut */
        FundsCheckOut: {
            /**
             * Open Count
             * @description Payouts requested or being sent.
             */
            open_count: number;
            /**
             * Open Santim
             * @description What they need, fees left out.
             */
            open_santim: number;
            /**
             * Bank Balance Santim
             * @description As last reported; null if never.
             */
            bank_balance_santim: number | null;
            /** Reported At */
            reported_at: string | null;
            /** Reported By */
            reported_by: string | null;
            /**
             * Paid Since Santim
             * @description Payouts paid since that report.
             */
            paid_since_santim: number;
            /**
             * Shortfall Santim
             * @description How much is missing: open - (reported - paid since). 0 when it is enough; null without a report.
             */
            shortfall_santim: number | null;
        };
        /** FundsReportIn */
        FundsReportIn: {
            /**
             * Balance Santim
             * @description What is in the platform's bank account now.
             */
            balance_santim: number;
            /** Note */
            note?: string | null;
        };
        /**
         * GeoJsonPolygon
         * @description A GeoJSON Polygon geometry (RFC 7946): the outer ring first, then any holes.
         *
         *     Each ring is closed (first position = last). Positions are ``[longitude, latitude]``.
         */
        GeoJsonPolygon: {
            /**
             * Type
             * @constant
             */
            type: "Polygon";
            /** Coordinates */
            coordinates: [
                number,
                number
            ][][];
        };
        /** GeoJsonPolygonOut */
        GeoJsonPolygonOut: {
            /**
             * Type
             * @constant
             */
            type: "Polygon";
            /** Coordinates */
            coordinates: number[][][];
        };
        /** GoogleLoginIn */
        GoogleLoginIn: {
            /**
             * Id Token
             * @description ID token from Google Sign-In.
             */
            id_token: string;
            /**
             * Role Hint
             * @description Role given to the user if this Google account is new.
             * @enum {string}
             */
            role_hint: "customer" | "courier" | "merchant_owner";
            /** Device Id */
            device_id?: string | null;
        };
        /** GoogleLoginOut */
        GoogleLoginOut: {
            /**
             * Token Type
             * @default bearer
             * @constant
             */
            token_type: "bearer";
            /** Access Token */
            access_token: string;
            /**
             * Access Token Expires In
             * @description Seconds.
             */
            access_token_expires_in: number;
            /** Refresh Token */
            refresh_token: string;
            /**
             * Refresh Token Expires In
             * @description Seconds.
             */
            refresh_token_expires_in: number;
            user: components["schemas"]["AuthUserOut"];
            /** Is New User */
            is_new_user: boolean;
        };
        /**
         * Granularity
         * @enum {string}
         */
        Granularity: "day" | "week" | "month";
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HealthResponse */
        HealthResponse: {
            /**
             * Status
             * @constant
             */
            status: "ok";
        };
        /**
         * HoursIn
         * @description One weekday: ``{"weekday": 6, "closed": true}`` or opening and closing times.
         */
        HoursIn: {
            /**
             * Weekday
             * @description 0 = Monday ... 6 = Sunday.
             */
            weekday: number;
            /**
             * Closed
             * @default false
             */
            closed: boolean;
            /**
             * Opens At
             * @example 08:00
             */
            opens_at?: string | null;
            /**
             * Closes At
             * @description Local time (Africa/Addis_Ababa). Before opens_at: closes after midnight.
             * @example 22:00
             */
            closes_at?: string | null;
        };
        /** HoursOut */
        HoursOut: {
            /** Weekday */
            weekday: number;
            /** Closed */
            closed: boolean;
            /** Opens At */
            opens_at: string | null;
            /** Closes At */
            closes_at: string | null;
        };
        /**
         * IconKey
         * @enum {string}
         */
        IconKey: "burger" | "pizza" | "injera-combo" | "tibs" | "kitfo" | "shiro-stew" | "chicken" | "fish" | "pasta" | "sandwich" | "salad" | "breakfast" | "fasting-food" | "cake-dessert" | "bakery-bread" | "ice-cream" | "coffee" | "juice" | "soft-drink" | "water" | "fruits" | "vegetables" | "grains-teff" | "dairy" | "eggs" | "butcher-meat" | "oil-spices" | "snacks" | "cleaning" | "personal-care" | "baby-care" | "medicine-otc" | "vitamins" | "first-aid" | "hygiene" | "envelope" | "box-small" | "box-medium" | "box-large" | "food-default" | "grocery-default" | "pharmacy-default" | "item-default";
        /** IdentityOut */
        IdentityOut: {
            provider: components["schemas"]["IdentityProvider"];
            /** Email */
            email: string | null;
            /** Email Verified */
            email_verified: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * IdentityProvider
         * @enum {string}
         */
        IdentityProvider: "phone" | "google";
        /** IssueIn */
        IssueIn: {
            type: components["schemas"]["DeliveryIssueType"];
            /**
             * Note
             * @description Required with OTHER.
             */
            note?: string | null;
            /**
             * Photo Key
             * @description A confirmed delivery_issue_photo upload of the caller.
             */
            photo_key?: string | null;
        };
        /** IssueOut */
        IssueOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Order Id
             * Format: uuid
             */
            order_id: string;
            type: components["schemas"]["DeliveryIssueType"];
            /** Note */
            note: string | null;
            /** Photo Key */
            photo_key: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * LandmarkCategory
         * @enum {string}
         */
        LandmarkCategory: "university" | "school" | "hospital" | "bus_station" | "train_station" | "hotel" | "market" | "government_office" | "bank" | "place_of_worship" | "area" | "other";
        /** LandmarkCreateIn */
        LandmarkCreateIn: {
            /** Name En */
            name_en: string;
            /** Name Am */
            name_am?: string | null;
            /** Name Om */
            name_om?: string | null;
            /**
             * Aliases
             * @default []
             */
            aliases: string[];
            category: components["schemas"]["LandmarkCategory"];
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /**
             * Is Active
             * @default true
             */
            is_active: boolean;
            /**
             * Needs Verification
             * @default false
             */
            needs_verification: boolean;
        };
        /** LandmarkOut */
        LandmarkOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name En */
            name_en: string;
            /** Name Am */
            name_am: string | null;
            /** Name Om */
            name_om: string | null;
            /** Aliases */
            aliases: string[];
            category: components["schemas"]["LandmarkCategory"];
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Is Active */
            is_active: boolean;
            /** Needs Verification */
            needs_verification: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * LandmarkUpdateIn
         * @description Only the fields sent change. Null clears ``name_am`` and ``name_om``.
         */
        LandmarkUpdateIn: {
            /** Name En */
            name_en?: string | null;
            /** Name Am */
            name_am?: string | null;
            /** Name Om */
            name_om?: string | null;
            /** Aliases */
            aliases?: string[] | null;
            category?: components["schemas"]["LandmarkCategory"] | null;
            /** Latitude */
            latitude?: number | null;
            /** Longitude */
            longitude?: number | null;
            /** Is Active */
            is_active?: boolean | null;
            /** Needs Verification */
            needs_verification?: boolean | null;
        };
        /**
         * Language
         * @enum {string}
         */
        Language: "en" | "am" | "om";
        /** LinkGoogleIn */
        LinkGoogleIn: {
            /**
             * Id Token
             * @description ID token from Google Sign-In.
             */
            id_token: string;
        };
        /** LiveCourierOut */
        LiveCourierOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Full Name */
            full_name: string;
            vehicle_type: components["schemas"]["VehicleType"];
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /**
             * Last Location At
             * Format: date-time
             */
            last_location_at: string;
            /** Location Fresh */
            location_fresh: boolean;
            /** Active Order Id */
            active_order_id: string | null;
            /** Active Order Short Code */
            active_order_short_code: string | null;
        };
        /** LiveDeliveryOut */
        LiveDeliveryOut: {
            /**
             * Order Id
             * Format: uuid
             */
            order_id: string;
            /** Short Code */
            short_code: string;
            status: components["schemas"]["OrderStatus"];
            dispatch_status: components["schemas"]["DispatchStatus"];
            /** Needs Attention */
            needs_attention: boolean;
            /** Courier Id */
            courier_id: string | null;
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Merchant Name */
            merchant_name: string;
            /** @description Null if the store has no location. */
            pickup: components["schemas"]["LivePointOut"] | null;
            dropoff: components["schemas"]["LivePointOut"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** LiveMapOut */
        LiveMapOut: {
            /**
             * Couriers
             * @description Online couriers with a known location.
             */
            couriers: components["schemas"]["LiveCourierOut"][];
            /**
             * Deliveries
             * @description Orders from accepted to on_the_way, oldest first.
             */
            deliveries: components["schemas"]["LiveDeliveryOut"][];
            /**
             * Truncated
             * @description True when either list hit its limit.
             */
            truncated: boolean;
            /**
             * Generated At
             * Format: date-time
             */
            generated_at: string;
        };
        /** LivePointOut */
        LivePointOut: {
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
        };
        /**
         * LocationIgnoredReason
         * @enum {string}
         */
        LocationIgnoredReason: "STALE" | "INACCURATE";
        /** LocationIn */
        LocationIn: {
            /**
             * Lat
             * @example 8.5414
             */
            lat: number;
            /**
             * Lng
             * @example 39.2689
             */
            lng: number;
            /**
             * Accuracy M
             * @description GPS accuracy radius, metres.
             */
            accuracy_m: number;
            /**
             * Recorded At
             * Format: date-time
             * @description When the phone took the fix. A time in the future counts as now.
             */
            recorded_at: string;
        };
        /** LocationOut */
        LocationOut: {
            /** Accepted */
            accepted: boolean;
            ignored_reason: components["schemas"]["LocationIgnoredReason"] | null;
            /**
             * Last Location At
             * @description The stored point's time.
             */
            last_location_at: string | null;
        };
        /** LogoutIn */
        LogoutIn: {
            /** Refresh Token */
            refresh_token: string;
        };
        /** MerchantAcceptIn */
        MerchantAcceptIn: {
            /**
             * Prep Minutes
             * @description How long the order will take to prepare; replaces the default estimate.
             */
            prep_minutes: number;
        };
        /** MerchantAdminOut */
        MerchantAdminOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Slug
             * @description Public URL name, fixed at creation.
             */
            slug: string | null;
            category: components["schemas"]["MerchantCategory"];
            /** Description */
            description: string | null;
            /** Phone */
            phone: string | null;
            /** Latitude */
            latitude: number | null;
            /** Longitude */
            longitude: number | null;
            /** Address Text */
            address_text: string | null;
            /** Logo Key */
            logo_key: string | null;
            /** Logo Url */
            logo_url: string | null;
            /** Cover Key */
            cover_key: string | null;
            /** Cover Url */
            cover_url: string | null;
            status: components["schemas"]["MerchantStatus"];
            /** Rejection Reason */
            rejection_reason: string | null;
            /** Is Open */
            is_open: boolean;
            /** Prep Time Default Min */
            prep_time_default_min: number;
            /**
             * Hours
             * @description Ordered by weekday.
             */
            hours: components["schemas"]["HoursOut"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Owner User Id
             * Format: uuid
             */
            owner_user_id: string;
            /**
             * Commission Rate Bps
             * @description Null: the platform default applies.
             */
            commission_rate_bps: number | null;
            /** Documents */
            documents: components["schemas"]["app__modules__merchants__schemas__AdminDocumentOut"][];
        };
        /**
         * MerchantCardOut
         * @description A merchant in a list or in search results.
         */
        MerchantCardOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Slug */
            slug: string | null;
            /** Name */
            name: string;
            category: components["schemas"]["MerchantCategory"];
            /** Description */
            description: string | null;
            /**
             * Logo Url
             * @description Small copy, when there is one.
             */
            logo_url: string | null;
            /**
             * Cover Url
             * @description Small copy, when there is one.
             */
            cover_url: string | null;
            /** Address Text */
            address_text: string | null;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /**
             * Distance M
             * @description Straight-line distance from lat/lng, metres.
             */
            distance_m: number;
            /**
             * Is Open Now
             * @description Open by today's hours in Africa/Addis_Ababa and switched open by the merchant.
             */
            is_open_now: boolean;
            /**
             * Rating Avg
             * @description 1 to 5; null before the first rating.
             */
            rating_avg: number | null;
            /** Rating Count */
            rating_count: number;
            /** Prep Time Default Min */
            prep_time_default_min: number;
        };
        /** MerchantCategoriesOut */
        MerchantCategoriesOut: {
            /**
             * Categories
             * @description The categories on, in display order (food, grocery_shop, pharmacy).
             */
            categories: components["schemas"]["MerchantCategory"][];
        };
        /**
         * MerchantCategory
         * @enum {string}
         */
        MerchantCategory: "food" | "grocery_shop" | "pharmacy";
        /** MerchantCategoryStateIn */
        MerchantCategoryStateIn: {
            /** Is Active */
            is_active: boolean;
        };
        /** MerchantCategoryStateOut */
        MerchantCategoryStateOut: {
            category: components["schemas"]["MerchantCategory"];
            /**
             * Is Active
             * @description Off: hidden from customers, and no new store can register in it.
             */
            is_active: boolean;
            /**
             * Merchant Count
             * @description Merchants of this category, in any status.
             */
            merchant_count: number;
            /**
             * Updated At
             * @description Last switched; null if never.
             */
            updated_at: string | null;
        };
        /** MerchantCreateIn */
        MerchantCreateIn: {
            /**
             * Description
             * @description Send null to remove it.
             */
            description?: string | null;
            /**
             * Phone
             * @description Ethiopian mobile number. Send null to remove it.
             */
            phone?: string | null;
            /** Latitude */
            latitude?: number | null;
            /** Longitude */
            longitude?: number | null;
            /**
             * Address Text
             * @description Send null to remove it.
             */
            address_text?: string | null;
            /**
             * Logo Key
             * @description object_key of a confirmed merchant_logo upload, or null.
             */
            logo_key?: string | null;
            /**
             * Cover Key
             * @description object_key of a confirmed merchant_logo upload, or null.
             */
            cover_key?: string | null;
            /** Prep Time Default Min */
            prep_time_default_min?: number | null;
            /**
             * Hours
             * @description Replaces the whole week. Weekdays left out have no hours (closed).
             */
            hours?: components["schemas"]["HoursIn"][] | null;
            /** Name */
            name: string;
            category: components["schemas"]["MerchantCategory"];
        };
        /** MerchantDeliveryAddressOut */
        MerchantDeliveryAddressOut: {
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Address Text */
            address_text: string;
            /** Landmark */
            landmark: string | null;
            /** Instructions */
            instructions: string | null;
        };
        /** MerchantDetailOut */
        MerchantDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Slug */
            slug: string | null;
            /** Name */
            name: string;
            category: components["schemas"]["MerchantCategory"];
            /** Description */
            description: string | null;
            /** Logo Url */
            logo_url: string | null;
            /** Cover Url */
            cover_url: string | null;
            /** Address Text */
            address_text: string | null;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /**
             * Distance M
             * @description Null unless lat and lng are sent.
             */
            distance_m: number | null;
            /** Is Open Now */
            is_open_now: boolean;
            /** Rating Avg */
            rating_avg: number | null;
            /** Rating Count */
            rating_count: number;
            /** Prep Time Default Min */
            prep_time_default_min: number;
            /**
             * Hours
             * @description Local times (Africa/Addis_Ababa), by weekday.
             */
            hours: components["schemas"]["HoursOut"][];
            /**
             * Sections
             * @description Sections with at least one available product, by sort_order.
             */
            sections: components["schemas"]["PublicSectionOut"][];
        };
        /**
         * MerchantDocumentStatus
         * @enum {string}
         */
        MerchantDocumentStatus: "pending" | "verified";
        /**
         * MerchantDocumentType
         * @enum {string}
         */
        MerchantDocumentType: "business_license" | "tin_certificate" | "pharmacy_license" | "id_card";
        /** MerchantEarningsOut */
        MerchantEarningsOut: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            /**
             * Days
             * @description Every day of the range, oldest first.
             */
            days: components["schemas"]["EarningsDayOut"][];
            totals: components["schemas"]["EarningsTotalsOut"];
            /**
             * Pending Payout Santim
             * @description Earned and not yet paid out, at the time of the request.
             */
            pending_payout_santim: number;
            /**
             * Requested Payout Santim
             * @description Part of pending_payout_santim in payouts requested or being sent.
             */
            requested_payout_santim: number;
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
        };
        /** MerchantOrderDetailOut */
        MerchantOrderDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            status: components["schemas"]["OrderStatus"];
            dispatch_status: components["schemas"]["DispatchStatus"];
            /**
             * Cancel Reason
             * @description Set when the order is cancelled, rejected or failed; a reason code for rejections (OUT_OF_STOCK, CLOSING, TOO_BUSY, OTHER, MERCHANT_TIMEOUT).
             */
            cancel_reason: string | null;
            /**
             * Customer Phone Masked
             * @example +2519******12
             */
            customer_phone_masked: string;
            /** @description Null until the merchant has accepted the order. */
            delivery_address: components["schemas"]["MerchantDeliveryAddressOut"] | null;
            /** Distance M */
            distance_m: number;
            /** Prep Minutes */
            prep_minutes: number;
            /** Subtotal Santim */
            subtotal_santim: number;
            /** Commission Santim */
            commission_santim: number;
            /** Total Santim */
            total_santim: number;
            /** Items */
            items: components["schemas"]["OrderItemOut"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Accepted At */
            accepted_at: string | null;
            /**
             * Accept Deadline At
             * @description While payment_confirmed: when the order is rejected automatically (MERCHANT_TIMEOUT) unless accepted or rejected first. Null in every other status.
             */
            accept_deadline_at: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * History
             * @description Every status change, oldest first.
             */
            history: components["schemas"]["StatusChangeOut"][];
        };
        /** MerchantOrderSummaryOut */
        MerchantOrderSummaryOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            status: components["schemas"]["OrderStatus"];
            dispatch_status: components["schemas"]["DispatchStatus"];
            /**
             * Item Count
             * @description Sum of the line quantities.
             */
            item_count: number;
            /** Subtotal Santim */
            subtotal_santim: number;
            /** Total Santim */
            total_santim: number;
            /** Prep Minutes */
            prep_minutes: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Accepted At */
            accepted_at: string | null;
            /**
             * Accept Deadline At
             * @description While payment_confirmed: when the order is rejected automatically (MERCHANT_TIMEOUT) unless accepted or rejected first. Null in every other status.
             */
            accept_deadline_at: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** MerchantOut */
        MerchantOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Slug
             * @description Public URL name, fixed at creation.
             */
            slug: string | null;
            category: components["schemas"]["MerchantCategory"];
            /** Description */
            description: string | null;
            /** Phone */
            phone: string | null;
            /** Latitude */
            latitude: number | null;
            /** Longitude */
            longitude: number | null;
            /** Address Text */
            address_text: string | null;
            /** Logo Key */
            logo_key: string | null;
            /** Logo Url */
            logo_url: string | null;
            /** Cover Key */
            cover_key: string | null;
            /** Cover Url */
            cover_url: string | null;
            status: components["schemas"]["MerchantStatus"];
            /** Rejection Reason */
            rejection_reason: string | null;
            /** Is Open */
            is_open: boolean;
            /** Prep Time Default Min */
            prep_time_default_min: number;
            /**
             * Hours
             * @description Ordered by weekday.
             */
            hours: components["schemas"]["HoursOut"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Documents */
            documents: components["schemas"]["app__modules__merchants__schemas__DocumentOut"][];
        };
        /**
         * MerchantOwnerMeOut
         * @description ``GET /merchants/me`` for the owner: everything, documents included.
         */
        MerchantOwnerMeOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Slug
             * @description Public URL name, fixed at creation.
             */
            slug: string | null;
            category: components["schemas"]["MerchantCategory"];
            /** Description */
            description: string | null;
            /** Phone */
            phone: string | null;
            /** Latitude */
            latitude: number | null;
            /** Longitude */
            longitude: number | null;
            /** Address Text */
            address_text: string | null;
            /** Logo Key */
            logo_key: string | null;
            /** Logo Url */
            logo_url: string | null;
            /** Cover Key */
            cover_key: string | null;
            /** Cover Url */
            cover_url: string | null;
            status: components["schemas"]["MerchantStatus"];
            /** Rejection Reason */
            rejection_reason: string | null;
            /** Is Open */
            is_open: boolean;
            /** Prep Time Default Min */
            prep_time_default_min: number;
            /**
             * Hours
             * @description Ordered by weekday.
             */
            hours: components["schemas"]["HoursOut"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Documents */
            documents: components["schemas"]["app__modules__merchants__schemas__DocumentOut"][];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            view: "owner";
        };
        /**
         * MerchantPayoutOut
         * @description A payout as the owner of the merchant it is for sees it.
         */
        MerchantPayoutOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Amount Santim */
            amount_santim: number;
            /**
             * Period Start
             * Format: date
             */
            period_start: string;
            /**
             * Period End
             * Format: date
             */
            period_end: string;
            status: components["schemas"]["PayoutStatus"];
            method: components["schemas"]["PayoutMethod"] | null;
            /**
             * Reference
             * @description The transfer's reference, once paid.
             */
            reference: string | null;
            /** Paid At */
            paid_at: string | null;
            kind: components["schemas"]["PayoutKind"];
            /**
             * Fee Santim
             * @description Taken out of amount_santim.
             */
            fee_santim: number;
            /**
             * Sent To
             * @description The account it goes to, number masked. Null for older payouts.
             */
            sent_to: string | null;
            /** Failed At */
            failed_at: string | null;
            /** Cancelled At */
            cancelled_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** MerchantPerformanceOut */
        MerchantPerformanceOut: {
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Merchant Name */
            merchant_name: string;
            /** Paid Orders */
            paid_orders: number;
            /** Delivered Orders */
            delivered_orders: number;
            /** Rejected Orders */
            rejected_orders: number;
            /** Cancelled Orders */
            cancelled_orders: number;
            /** Failed Orders */
            failed_orders: number;
            /** Gmv Santim */
            gmv_santim: number;
            /** Commission Santim */
            commission_santim: number;
            /**
             * Average Order Santim
             * @description Delivered total / delivered orders, rounded.
             */
            average_order_santim: number;
        };
        /** MerchantRefOut */
        MerchantRefOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Slug */
            slug: string | null;
            /** Name */
            name: string;
            /** Distance M */
            distance_m: number;
            /** Is Open Now */
            is_open_now: boolean;
        };
        /** MerchantRejectIn */
        MerchantRejectIn: {
            reason_code: components["schemas"]["RejectReasonCode"];
            /**
             * Note
             * @description Free text for the record; required with OTHER.
             */
            note?: string | null;
        };
        /**
         * MerchantStaffMeOut
         * @description ``GET /merchants/me`` for staff: the store's information only.
         */
        MerchantStaffMeOut: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            view: "staff";
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Slug */
            slug: string | null;
            category: components["schemas"]["MerchantCategory"];
            /** Description */
            description: string | null;
            /** Phone */
            phone: string | null;
            /** Latitude */
            latitude: number | null;
            /** Longitude */
            longitude: number | null;
            /** Address Text */
            address_text: string | null;
            /** Logo Url */
            logo_url: string | null;
            /** Cover Url */
            cover_url: string | null;
            /** Is Open */
            is_open: boolean;
            /** Prep Time Default Min */
            prep_time_default_min: number;
            /**
             * Hours
             * @description Ordered by weekday.
             */
            hours: components["schemas"]["HoursOut"][];
        };
        /**
         * MerchantStaffRole
         * @enum {string}
         */
        MerchantStaffRole: "owner" | "staff";
        /**
         * MerchantStatus
         * @enum {string}
         */
        MerchantStatus: "draft" | "submitted" | "approved" | "rejected" | "suspended";
        /** MerchantSummaryOut */
        MerchantSummaryOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Owner User Id
             * Format: uuid
             */
            owner_user_id: string;
            /** Name */
            name: string;
            category: components["schemas"]["MerchantCategory"];
            status: components["schemas"]["MerchantStatus"];
            /** Phone */
            phone: string | null;
            /** Address Text */
            address_text: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * MerchantUpdateIn
         * @description Only the fields sent change.
         */
        MerchantUpdateIn: {
            /**
             * Description
             * @description Send null to remove it.
             */
            description?: string | null;
            /**
             * Phone
             * @description Ethiopian mobile number. Send null to remove it.
             */
            phone?: string | null;
            /** Latitude */
            latitude?: number | null;
            /** Longitude */
            longitude?: number | null;
            /**
             * Address Text
             * @description Send null to remove it.
             */
            address_text?: string | null;
            /**
             * Logo Key
             * @description object_key of a confirmed merchant_logo upload, or null.
             */
            logo_key?: string | null;
            /**
             * Cover Key
             * @description object_key of a confirmed merchant_logo upload, or null.
             */
            cover_key?: string | null;
            /** Prep Time Default Min */
            prep_time_default_min?: number | null;
            /**
             * Hours
             * @description Replaces the whole week. Weekdays left out have no hours (closed).
             */
            hours?: components["schemas"]["HoursIn"][] | null;
            /** Name */
            name?: string | null;
            /** @description Only while draft or rejected (409 CATEGORY_LOCKED). */
            category?: components["schemas"]["MerchantCategory"] | null;
            /** Is Open */
            is_open?: boolean | null;
        };
        /** MerchantsReportOut */
        MerchantsReportOut: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            /**
             * Rows
             * @description Largest GMV first.
             */
            rows: components["schemas"]["MerchantPerformanceOut"][];
        };
        /** NameApprovalIn */
        NameApprovalIn: {
            /**
             * Reason
             * @example Licence shows the owner's name
             */
            reason: string;
        };
        /** NearbyCourierOut */
        NearbyCourierOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Full Name */
            full_name: string;
            vehicle_type: components["schemas"]["VehicleType"];
            /** Phone */
            phone: string | null;
            /** Rating Avg */
            rating_avg: number | null;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /**
             * Last Location At
             * Format: date-time
             */
            last_location_at: string;
            /**
             * Distance M
             * @description Straight-line distance from the merchant.
             */
            distance_m: number;
            /**
             * Location Fresh
             * @description Location from the last 2 minutes.
             */
            location_fresh: boolean;
            /**
             * Active Order Id
             * @description Set when busy with another order.
             */
            active_order_id: string | null;
            /**
             * Assignable
             * @description Free with a fresh location: POST /reassign with this courier will work.
             */
            assignable: boolean;
        };
        /**
         * NotificationKind
         * @description What a notification is about; also its template key and the push ``data.type``.
         * @enum {string}
         */
        NotificationKind: "payment_confirmed" | "order_accepted" | "order_rejected" | "courier_assigned" | "order_picked_up" | "order_delivered" | "refund" | "new_order" | "new_offer" | "parcel_courier_assigned" | "parcel_picked_up" | "parcel_delivered" | "parcel_refused" | "parcel_returning" | "parcel_returned" | "parcel_refund" | "parcel_new_offer" | "job_reassigned" | "payout_paid" | "payout_failed" | "payout_account_needed" | "payout_account_changed";
        /** NotificationOut */
        NotificationOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            kind: components["schemas"]["NotificationKind"];
            /** Title */
            title: string;
            /** Body */
            body: string;
            language: components["schemas"]["Language"];
            /** Order Id */
            order_id: string | null;
            /**
             * Data
             * @description What the push carried: type, event_id, order_id, short_code, and for new_offer offer_id and expires_at.
             */
            data: {
                [key: string]: string;
            };
            /**
             * Pushed
             * @description True once at least one of the user's devices took the push.
             */
            pushed: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * OfferDropOffOut
         * @description Where the order goes: the point only. The address and the customer's
         *     instructions are shown once the courier has the order.
         */
        OfferDropOffOut: {
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
        };
        /** OfferMerchantOut */
        OfferMerchantOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Address Text */
            address_text: string;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
        };
        /** OfferOut */
        OfferOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Order Id
             * Format: uuid
             */
            order_id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            status: components["schemas"]["OfferStatus"];
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /**
             * Seconds Left
             * @description Seconds until the offer expires, by the server's clock.
             */
            seconds_left: number;
            merchant: components["schemas"]["OfferMerchantOut"];
            drop_off: components["schemas"]["OfferDropOffOut"];
            /**
             * Distance To Merchant M
             * @description From the courier when the offer was made.
             */
            distance_to_merchant_m: number;
            /**
             * Delivery Distance M
             * @description Road distance merchant to drop-off.
             */
            delivery_distance_m: number;
            /** Courier Earning Santim */
            courier_earning_santim: number;
            /** Item Count */
            item_count: number;
        };
        /**
         * OfferStatus
         * @enum {string}
         */
        OfferStatus: "offered" | "accepted" | "declined" | "expired";
        /** OptionCreateIn */
        OptionCreateIn: {
            /**
             * Name
             * @example Large
             */
            name: string;
            /**
             * Price Delta Santim
             * @description Added to the product price, santim.
             * @default 0
             */
            price_delta_santim: number;
            /**
             * Is Available
             * @default true
             */
            is_available: boolean;
            /**
             * Sort Order
             * @description Lower comes first.
             * @default 0
             */
            sort_order: number;
        };
        /**
         * OptionGroupCreateIn
         * @description ``min_select <= max_select``; ``required`` exactly when ``min_select >= 1``.
         */
        OptionGroupCreateIn: {
            /**
             * Name
             * @example Size
             */
            name: string;
            /**
             * Min Select
             * @default 0
             */
            min_select: number;
            /**
             * Max Select
             * @default 1
             */
            max_select: number;
            /**
             * Required
             * @default false
             */
            required: boolean;
            /**
             * Sort Order
             * @description Lower comes first.
             * @default 0
             */
            sort_order: number;
            /** Options */
            options?: components["schemas"]["OptionCreateIn"][];
        };
        /** OptionGroupOut */
        OptionGroupOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Min Select */
            min_select: number;
            /** Max Select */
            max_select: number;
            /** Required */
            required: boolean;
            /** Sort Order */
            sort_order: number;
            /** Options */
            options: components["schemas"]["OptionOut"][];
        };
        /** OptionGroupUpdateIn */
        OptionGroupUpdateIn: {
            /** Name */
            name?: string | null;
            /** Min Select */
            min_select?: number | null;
            /** Max Select */
            max_select?: number | null;
            /** Required */
            required?: boolean | null;
            /** Sort Order */
            sort_order?: number | null;
        };
        /** OptionOut */
        OptionOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Price Delta Santim */
            price_delta_santim: number;
            /** Is Available */
            is_available: boolean;
            /** Sort Order */
            sort_order: number;
        };
        /** OptionUpdateIn */
        OptionUpdateIn: {
            /** Name */
            name?: string | null;
            /** Price Delta Santim */
            price_delta_santim?: number | null;
            /** Is Available */
            is_available?: boolean | null;
            /** Sort Order */
            sort_order?: number | null;
        };
        /**
         * OrderCourierOut
         * @description The courier delivering the order, as the customer sees them.
         */
        OrderCourierOut: {
            /** Full Name */
            full_name: string;
            vehicle_type: components["schemas"]["VehicleType"];
            /**
             * Rating Avg
             * @description Null until the courier's first rating.
             */
            rating_avg: string | null;
            /** Rating Count */
            rating_count: number;
            /**
             * Phone
             * @description The courier's phone, to call them; only while the order is courier_assigned, picked_up or on_the_way.
             * @example +251911234567
             */
            phone: string | null;
            /**
             * Latitude
             * @description The courier's last known position; only while picked_up or on_the_way.
             */
            latitude: number | null;
            /** Longitude */
            longitude: number | null;
            /**
             * Location At
             * @description When that position was recorded.
             */
            location_at: string | null;
        };
        /** OrderDetailOut */
        OrderDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Merchant Name */
            merchant_name: string;
            status: components["schemas"]["OrderStatus"];
            delivery_address: components["schemas"]["DeliveryAddressOut"];
            /** Distance M */
            distance_m: number;
            /** Subtotal Santim */
            subtotal_santim: number;
            /** Delivery Fee Santim */
            delivery_fee_santim: number;
            /** Service Fee Santim */
            service_fee_santim: number;
            /** Discount Santim */
            discount_santim: number;
            /** Total Santim */
            total_santim: number;
            /** Items */
            items: components["schemas"]["OrderItemOut"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** @description The courier search, which runs while the merchant prepares the order. */
            dispatch_status: components["schemas"]["DispatchStatus"];
            /**
             * Delivery Otp
             * @description The 4-digit code to give the courier at the door; only while the order is picked_up or on_the_way.
             * @example 4821
             */
            delivery_otp?: string | null;
            /**
             * Cancel Reason
             * @description Set when the order is cancelled, rejected or failed.
             */
            cancel_reason: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * History
             * @description Every status change, oldest first.
             */
            history: components["schemas"]["StatusChangeOut"][];
            /**
             * Can Cancel
             * @description Whether POST /orders/{id}/cancel is allowed now (before the merchant accepts).
             * @default false
             */
            can_cancel: boolean;
            /**
             * Prep Ready At
             * @description When the merchant expects the order to be ready: acceptance time plus the preparation estimate. Null until accepted.
             */
            prep_ready_at?: string | null;
            /** @description Null until dispatch assigns a courier. */
            courier?: components["schemas"]["OrderCourierOut"] | null;
            payment?: components["schemas"]["OrderPaymentOut"] | null;
            /**
             * Reviewed Targets
             * @description What the customer has already rated for this order.
             */
            reviewed_targets?: components["schemas"]["ReviewTarget"][];
        };
        /** OrderItemOptionOut */
        OrderItemOptionOut: {
            /**
             * Option Id
             * Format: uuid
             */
            option_id: string;
            /** Group Name */
            group_name: string;
            /** Name */
            name: string;
            /** Price Delta Santim */
            price_delta_santim: number;
        };
        /** OrderItemOut */
        OrderItemOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Product Id */
            product_id: string | null;
            /** Product Name */
            product_name: string;
            /**
             * @description The product's icon when the order was placed.
             * @default item-default
             */
            icon_key: components["schemas"]["IconKey"];
            /** Options */
            options: components["schemas"]["OrderItemOptionOut"][];
            /** Unit Price Santim */
            unit_price_santim: number;
            /** Quantity */
            quantity: number;
            /** Line Total Santim */
            line_total_santim: number;
            /** Note */
            note: string | null;
        };
        /** OrderOut */
        OrderOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Merchant Name */
            merchant_name: string;
            status: components["schemas"]["OrderStatus"];
            delivery_address: components["schemas"]["DeliveryAddressOut"];
            /** Distance M */
            distance_m: number;
            /** Subtotal Santim */
            subtotal_santim: number;
            /** Delivery Fee Santim */
            delivery_fee_santim: number;
            /** Service Fee Santim */
            service_fee_santim: number;
            /** Discount Santim */
            discount_santim: number;
            /** Total Santim */
            total_santim: number;
            /** Items */
            items: components["schemas"]["OrderItemOut"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * OrderPaymentOut
         * @description The payment of the order's checkout (shared by every order of a multi-merchant checkout).
         */
        OrderPaymentOut: {
            method: components["schemas"]["PaymentMethod"];
            /** @description Null before any payment attempt. */
            provider: components["schemas"]["PaymentProviderName"] | null;
            /** @description Null before any payment attempt. */
            status: components["schemas"]["PaymentStatus"] | null;
            /**
             * Reference
             * @description The provider's transaction reference, else our tx_ref; for receipts and support.
             * @example DP-0193f1c2a7b84c4e
             */
            reference: string | null;
            /**
             * Amount Santim
             * @description What the checkout's payment was for.
             */
            amount_santim: number | null;
            /** Paid At */
            paid_at: string | null;
        };
        /**
         * OrderStatus
         * @description The merchant- and customer-facing lifecycle (SRS 4.2).
         *
         *     Only ``app.modules.orders.state_machine`` changes it; see the transition
         *     table there. ``delivered``, ``cancelled``, ``rejected`` and ``failed`` are
         *     final.
         * @enum {string}
         */
        OrderStatus: "pending_payment" | "payment_confirmed" | "accepted" | "preparing" | "ready_for_pickup" | "courier_assigned" | "picked_up" | "on_the_way" | "delivered" | "cancelled" | "rejected" | "failed";
        /** OrderSummaryOut */
        OrderSummaryOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AD-7K3Q9
             */
            short_code: string;
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Merchant Name */
            merchant_name: string;
            status: components["schemas"]["OrderStatus"];
            /**
             * Item Count
             * @description Sum of the line quantities.
             */
            item_count: number;
            /** Total Santim */
            total_santim: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** OtpRequestIn */
        OtpRequestIn: {
            /**
             * Phone
             * @example 0911234567
             */
            phone: string;
            /**
             * Purpose
             * @constant
             */
            purpose: "login";
        };
        /** OtpRequestOut */
        OtpRequestOut: {
            /**
             * Expires In
             * @description Seconds until the code expires.
             */
            expires_in: number;
            /**
             * Resend After
             * @description Seconds before another code can be requested.
             */
            resend_after: number;
            /**
             * Test Code
             * @description The code itself, for testing: set only when the server runs with OTP_SHOW_CODE=true (never in production). Apps show it on screen.
             */
            test_code?: string | null;
        };
        /** OtpVerifyIn */
        OtpVerifyIn: {
            /**
             * Phone
             * @example 0911234567
             */
            phone: string;
            /** Code */
            code: string;
            /**
             * Role Hint
             * @description Role given to the user if this phone is new.
             * @enum {string}
             */
            role_hint: "customer" | "courier" | "merchant_owner";
            /** Device Id */
            device_id?: string | null;
        };
        /** OtpVerifyOut */
        OtpVerifyOut: {
            /**
             * Token Type
             * @default bearer
             * @constant
             */
            token_type: "bearer";
            /** Access Token */
            access_token: string;
            /**
             * Access Token Expires In
             * @description Seconds.
             */
            access_token_expires_in: number;
            /** Refresh Token */
            refresh_token: string;
            /**
             * Refresh Token Expires In
             * @description Seconds.
             */
            refresh_token_expires_in: number;
            user: components["schemas"]["AuthUserOut"];
            /** Is New User */
            is_new_user: boolean;
        };
        /**
         * OverviewOut
         * @description Platform totals now, and today's activity (``day``, Africa/Addis_Ababa).
         */
        OverviewOut: {
            /**
             * Generated At
             * Format: date-time
             * @description When these numbers were computed (cached 30 s).
             */
            generated_at: string;
            /**
             * Day
             * Format: date
             * @description Today in Africa/Addis_Ababa.
             */
            day: string;
            /**
             * Customers Total
             * @description Customer accounts that are not deleted.
             */
            customers_total: number;
            /** Merchants Approved */
            merchants_approved: number;
            /** Couriers Approved */
            couriers_approved: number;
            /**
             * Couriers Online
             * @description Approved couriers online right now.
             */
            couriers_online: number;
            /**
             * Orders Today
             * @description Orders placed today.
             */
            orders_today: number;
            /**
             * Orders Today By Status
             * @description Orders placed today by their current status; every status is listed.
             */
            orders_today_by_status: components["schemas"]["StatusCount"][];
            /**
             * Deliveries Completed Today
             * @description Orders delivered today.
             */
            deliveries_completed_today: number;
            /**
             * Orders Cancelled Today
             * @description Orders cancelled today.
             */
            orders_cancelled_today: number;
            /**
             * Sales Today Santim
             * @description Total paid for the orders delivered today.
             */
            sales_today_santim: number;
            /**
             * Platform Earnings Today Santim
             * @description Net change of the platform's ledger account today: commission and fees minus courier shares, discounts, refunds and adjustments.
             */
            platform_earnings_today_santim: number;
            /**
             * Orders Needing Attention
             * @description Orders flagged for an admin, any day.
             */
            orders_needing_attention: number;
        };
        /** Page[AdminCourierBonusOut] */
        Page_AdminCourierBonusOut_: {
            /** Items */
            items: components["schemas"]["AdminCourierBonusOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[AdminOrderSummaryOut] */
        Page_AdminOrderSummaryOut_: {
            /** Items */
            items: components["schemas"]["AdminOrderSummaryOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[AdminParcelSummaryOut] */
        Page_AdminParcelSummaryOut_: {
            /** Items */
            items: components["schemas"]["AdminParcelSummaryOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[AdminPaymentOut] */
        Page_AdminPaymentOut_: {
            /** Items */
            items: components["schemas"]["AdminPaymentOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[AdminUserOut] */
        Page_AdminUserOut_: {
            /** Items */
            items: components["schemas"]["AdminUserOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[AuditLogOut] */
        Page_AuditLogOut_: {
            /** Items */
            items: components["schemas"]["AuditLogOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[CategoryAdminOut] */
        Page_CategoryAdminOut_: {
            /** Items */
            items: components["schemas"]["CategoryAdminOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[ComplaintOut] */
        Page_ComplaintOut_: {
            /** Items */
            items: components["schemas"]["ComplaintOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[CourierBonusOut] */
        Page_CourierBonusOut_: {
            /** Items */
            items: components["schemas"]["CourierBonusOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[CourierParcelEarningOut] */
        Page_CourierParcelEarningOut_: {
            /** Items */
            items: components["schemas"]["CourierParcelEarningOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[CourierPayoutOut] */
        Page_CourierPayoutOut_: {
            /** Items */
            items: components["schemas"]["CourierPayoutOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[CourierSummaryOut] */
        Page_CourierSummaryOut_: {
            /** Items */
            items: components["schemas"]["CourierSummaryOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[CustomerBalanceOut] */
        Page_CustomerBalanceOut_: {
            /** Items */
            items: components["schemas"]["CustomerBalanceOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[CustomerSummaryOut] */
        Page_CustomerSummaryOut_: {
            /** Items */
            items: components["schemas"]["CustomerSummaryOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[DeliveryHistoryOut] */
        Page_DeliveryHistoryOut_: {
            /** Items */
            items: components["schemas"]["DeliveryHistoryOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[ExportOut] */
        Page_ExportOut_: {
            /** Items */
            items: components["schemas"]["ExportOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[LandmarkOut] */
        Page_LandmarkOut_: {
            /** Items */
            items: components["schemas"]["LandmarkOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[MerchantCardOut] */
        Page_MerchantCardOut_: {
            /** Items */
            items: components["schemas"]["MerchantCardOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[MerchantOrderSummaryOut] */
        Page_MerchantOrderSummaryOut_: {
            /** Items */
            items: components["schemas"]["MerchantOrderSummaryOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[MerchantPayoutOut] */
        Page_MerchantPayoutOut_: {
            /** Items */
            items: components["schemas"]["MerchantPayoutOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[MerchantSummaryOut] */
        Page_MerchantSummaryOut_: {
            /** Items */
            items: components["schemas"]["MerchantSummaryOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[NotificationOut] */
        Page_NotificationOut_: {
            /** Items */
            items: components["schemas"]["NotificationOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[OrderSummaryOut] */
        Page_OrderSummaryOut_: {
            /** Items */
            items: components["schemas"]["OrderSummaryOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[ParcelSummaryOut] */
        Page_ParcelSummaryOut_: {
            /** Items */
            items: components["schemas"]["ParcelSummaryOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[PartyBalanceOut] */
        Page_PartyBalanceOut_: {
            /** Items */
            items: components["schemas"]["PartyBalanceOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[PayoutAccountChangeOut] */
        Page_PayoutAccountChangeOut_: {
            /** Items */
            items: components["schemas"]["PayoutAccountChangeOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[PayoutBatchOut] */
        Page_PayoutBatchOut_: {
            /** Items */
            items: components["schemas"]["PayoutBatchOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[PayoutOut] */
        Page_PayoutOut_: {
            /** Items */
            items: components["schemas"]["PayoutOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[ProductOut] */
        Page_ProductOut_: {
            /** Items */
            items: components["schemas"]["ProductOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[PromoCodeOut] */
        Page_PromoCodeOut_: {
            /** Items */
            items: components["schemas"]["PromoCodeOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[RefundOut] */
        Page_RefundOut_: {
            /** Items */
            items: components["schemas"]["RefundOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /** Page[ZoneOut] */
        Page_ZoneOut_: {
            /** Items */
            items: components["schemas"]["ZoneOut"][];
            /**
             * Page
             * @description 1-based page number.
             */
            page: number;
            /** Page Size */
            page_size: number;
            /**
             * Has Next
             * @description True when another page follows.
             */
            has_next: boolean;
        };
        /**
         * ParcelAdminAction
         * @enum {string}
         */
        ParcelAdminAction: "reassign" | "return" | "fail" | "refund" | "unlock_code" | "resolve";
        /**
         * ParcelAttention
         * @description The admins' needs-attention tab groups flagged parcels by kind.
         *
         *     ``no_courier``: still searching after ``NO_COURIER_ATTENTION_MIN`` minutes, or
         *     dispatch gave up; ``refused``: refused at pickup; ``code_locked``: too many
         *     wrong pickup or delivery codes; ``recipient_unreachable``: the courier says
         *     so; ``other``: any other flag (another issue, a payment mismatch).
         * @enum {string}
         */
        ParcelAttention: "no_courier" | "refused" | "code_locked" | "recipient_unreachable" | "other";
        /** ParcelCancelIn */
        ParcelCancelIn: {
            /** Reason */
            reason?: string | null;
        };
        /**
         * ParcelConfigOut
         * @description What the sender app needs before sending: whether parcels are on, and fees and limits.
         */
        ParcelConfigOut: {
            /**
             * Enabled
             * @description Off: hide AdamaGo Send; quote and create are 403.
             */
            enabled: boolean;
            /**
             * Cancellation Fee Santim
             * @description Kept for the courier when the sender cancels after assignment, or the courier refuses the parcel.
             */
            cancellation_fee_santim: number;
            /** Max Declared Value Santim */
            max_declared_value_santim: number;
            /**
             * Free Wait Min
             * @description Minutes a courier waits for free at a stop.
             */
            free_wait_min: number;
            /** Sizes */
            sizes: {
                [key: string]: components["schemas"]["ParcelConfigSizeOut"];
            };
        };
        /** ParcelConfigSizeOut */
        ParcelConfigSizeOut: {
            /**
             * Base Fee Santim
             * @description The size's price up to its base distance.
             */
            base_fee_santim: number;
        };
        /**
         * ParcelCreateIn
         * @description No amounts are accepted: the parcel is priced exactly as quoted.
         */
        ParcelCreateIn: {
            /**
             * Quote Id
             * Format: uuid
             */
            quote_id: string;
            pickup: components["schemas"]["PickupDetailsIn"];
            dropoff: components["schemas"]["DropoffDetailsIn"];
            /**
             * Description
             * @description What is inside, e.g. 'Two books'.
             */
            description: string;
            /**
             * Declared Value Santim
             * @description At most the max_declared_value_santim setting in force.
             */
            declared_value_santim: number;
            /**
             * Photo Keys
             * @description Object keys of the sender's confirmed parcel_photo uploads.
             */
            photo_keys?: string[];
            /**
             * Prohibited Items Confirmed
             * @description Must be true: the sender confirms the parcel holds no prohibited items.
             */
            prohibited_items_confirmed: boolean;
        };
        /** ParcelDeliverIn */
        ParcelDeliverIn: {
            /**
             * Delivery Code
             * @description The recipient's code (the sender's while the parcel comes back).
             */
            delivery_code: string;
        };
        /** ParcelDetailOut */
        ParcelDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AS-4F7KQ
             */
            short_code: string;
            status: components["schemas"]["ParcelStatus"];
            size: components["schemas"]["ParcelSize"];
            pickup: components["schemas"]["ParcelLocationOut"];
            dropoff: components["schemas"]["ParcelDropoffOut"];
            /** Description */
            description: string;
            /** Declared Value Santim */
            declared_value_santim: number;
            /** Photo Keys */
            photo_keys: string[];
            /**
             * Prohibited Items Confirmed At
             * Format: date-time
             */
            prohibited_items_confirmed_at: string;
            /** Distance M */
            distance_m: number;
            /** Base Fee Santim */
            base_fee_santim: number;
            /** Distance Fee Santim */
            distance_fee_santim: number;
            /** Total Santim */
            total_santim: number;
            /** Settings Version */
            settings_version: number;
            /** Cancel Reason */
            cancel_reason: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Pickup Code
             * @description Give it to the courier at pickup; shown from payment until pickup.
             */
            pickup_code?: string | null;
            /**
             * Return Code
             * @description While the parcel comes back: give it to the courier to take it back.
             */
            return_code?: string | null;
            /**
             * Test Delivery Code
             * @description Test servers only (OTP_SHOW_CODE): the recipient's delivery code, from pickup until delivery, since test servers send no real SMS. Always null in production.
             */
            test_delivery_code?: string | null;
            /**
             * Cancellation Fee Santim
             * @description Kept for the courier after a late cancel or a refusal.
             */
            cancellation_fee_santim?: number | null;
            refusal_reason?: components["schemas"]["RefusalReason"] | null;
            /**
             * History
             * @description Status changes, oldest first.
             */
            history: components["schemas"]["ParcelStatusChangeOut"][];
        };
        /** ParcelDropoffOut */
        ParcelDropoffOut: {
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Address Text */
            address_text: string;
            /** Landmark */
            landmark: string | null;
            /** Instructions */
            instructions: string | null;
            /** Contact Name */
            contact_name: string;
            /** Contact Phone */
            contact_phone: string;
            /** Recipient Name */
            recipient_name: string;
            /** Recipient Phone */
            recipient_phone: string;
        };
        /**
         * ParcelEarningKind
         * @enum {string}
         */
        ParcelEarningKind: "parcel" | "cancellation_fee";
        /** ParcelIssueIn */
        ParcelIssueIn: {
            type: components["schemas"]["ParcelIssueType"];
            /**
             * Note
             * @description Required with OTHER.
             */
            note?: string | null;
            /**
             * Photo Key
             * @description A confirmed parcel_courier_photo upload of the caller.
             */
            photo_key?: string | null;
        };
        /** ParcelIssueOut */
        ParcelIssueOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Parcel Id
             * Format: uuid
             */
            parcel_id: string;
            type: components["schemas"]["ParcelIssueType"];
            /** Note */
            note: string | null;
            /** Photo Key */
            photo_key: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * ParcelIssueType
         * @enum {string}
         */
        ParcelIssueType: "SENDER_UNREACHABLE" | "RECIPIENT_UNREACHABLE" | "WRONG_LOCATION" | "PARCEL_DAMAGED" | "OTHER";
        /** ParcelLocationOut */
        ParcelLocationOut: {
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
            /** Address Text */
            address_text: string;
            /** Landmark */
            landmark: string | null;
            /** Instructions */
            instructions: string | null;
            /** Contact Name */
            contact_name: string;
            /** Contact Phone */
            contact_phone: string;
        };
        /**
         * ParcelOfferAreaOut
         * @description Roughly where: the zone and the point rounded to about 1 km. The address,
         *     contact names and phones are shown only once the courier accepted.
         */
        ParcelOfferAreaOut: {
            /**
             * Area Name
             * @description The delivery zone the point is in.
             */
            area_name: string | null;
            /** Latitude */
            latitude: number;
            /** Longitude */
            longitude: number;
        };
        /**
         * ParcelOfferOut
         * @description A parcel (AdamaGo Send) offered to the courier.
         */
        ParcelOfferOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Parcel Id
             * Format: uuid
             */
            parcel_id: string;
            /**
             * Short Code
             * @example AS-4F7KQ
             */
            short_code: string;
            status: components["schemas"]["OfferStatus"];
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /**
             * Seconds Left
             * @description Seconds until the offer expires, by the server's clock.
             */
            seconds_left: number;
            size: components["schemas"]["ParcelSize"];
            pickup: components["schemas"]["ParcelOfferAreaOut"];
            dropoff: components["schemas"]["ParcelOfferAreaOut"];
            /**
             * Distance To Pickup M
             * @description From the courier when the offer was made.
             */
            distance_to_pickup_m: number;
            /**
             * Distance M
             * @description Road distance pickup to drop-off.
             */
            distance_m: number;
            /** Courier Earning Santim */
            courier_earning_santim: number;
        };
        /** ParcelPointIn */
        ParcelPointIn: {
            /**
             * Latitude
             * @example 8.5414
             */
            latitude: number;
            /**
             * Longitude
             * @example 39.2689
             */
            longitude: number;
        };
        /** ParcelQuoteIn */
        ParcelQuoteIn: {
            pickup: components["schemas"]["ParcelPointIn"];
            dropoff: components["schemas"]["ParcelPointIn"];
            size: components["schemas"]["ParcelSize"];
        };
        /** ParcelQuoteOut */
        ParcelQuoteOut: {
            /**
             * Quote Id
             * Format: uuid
             */
            quote_id: string;
            /**
             * Expires At
             * Format: date-time
             * @description Create the parcel before this, or quote again.
             */
            expires_at: string;
            size: components["schemas"]["ParcelSize"];
            /**
             * Distance M
             * @description Road distance (straight line x 1.3) the fee is based on.
             */
            distance_m: number;
            /** Base Fee Santim */
            base_fee_santim: number;
            /**
             * Distance Fee Santim
             * @description Beyond the size's base distance, capped.
             */
            distance_fee_santim: number;
            /**
             * Total Santim
             * @description base_fee + distance_fee: what the sender pays.
             */
            total_santim: number;
            /** Settings Version */
            settings_version: number;
            /**
             * Eligible Vehicle Types
             * @description Courier vehicles that may carry this parcel.
             */
            eligible_vehicle_types: components["schemas"]["VehicleType"][];
        };
        /**
         * ParcelSettingsValues
         * @description AdamaGo Send (parcel delivery) settings; the ``PUT /admin/settings/parcels`` body.
         */
        "ParcelSettingsValues-Input": {
            /**
             * Enabled
             * @description Off: customers cannot quote or send parcels (403).
             */
            enabled: boolean;
            sizes: components["schemas"]["ParcelSizesPricing-Input"];
            /** Free Wait Min */
            free_wait_min: number;
            /**
             * Wait Fee Per Min Santim
             * @description Charged after free_wait_min.
             */
            wait_fee_per_min_santim: number;
            /** Cancellation Fee Santim */
            cancellation_fee_santim: number;
            /**
             * Return Fee Bps
             * @description Fee to return an undeliverable parcel, bps of its fee.
             */
            return_fee_bps: number;
            /** Max Declared Value Santim */
            max_declared_value_santim: number;
            /**
             * Courier Share Bps
             * @description Courier's share of the parcel fee (8000 = 80 %).
             */
            courier_share_bps: number;
        };
        /**
         * ParcelSettingsValues
         * @description AdamaGo Send (parcel delivery) settings; the ``PUT /admin/settings/parcels`` body.
         */
        "ParcelSettingsValues-Output": {
            /**
             * Enabled
             * @description Off: customers cannot quote or send parcels (403).
             */
            enabled: boolean;
            sizes: components["schemas"]["ParcelSizesPricing-Output"];
            /** Free Wait Min */
            free_wait_min: number;
            /**
             * Wait Fee Per Min Santim
             * @description Charged after free_wait_min.
             */
            wait_fee_per_min_santim: number;
            /** Cancellation Fee Santim */
            cancellation_fee_santim: number;
            /**
             * Return Fee Bps
             * @description Fee to return an undeliverable parcel, bps of its fee.
             */
            return_fee_bps: number;
            /** Max Declared Value Santim */
            max_declared_value_santim: number;
            /**
             * Courier Share Bps
             * @description Courier's share of the parcel fee (8000 = 80 %).
             */
            courier_share_bps: number;
        };
        /**
         * ParcelSettlementChoice
         * @description Where the money of a parcel failed with less than a full refund goes (FX6 for parcels).
         *
         *     ``retain_platform``: the platform keeps what was not refunded.
         *     ``compensate_courier``: the courier earns ``courier_earning_santim`` out of it,
         *     the platform the rest (it funds any shortfall).
         * @enum {string}
         */
        ParcelSettlementChoice: "retain_platform" | "compensate_courier";
        /** ParcelSettlementIn */
        ParcelSettlementIn: {
            /** @description retain_platform: the platform keeps what was not refunded. compensate_courier: the courier earns courier_earning_santim out of it (the parcel must have a courier), the platform the rest. */
            choice: components["schemas"]["ParcelSettlementChoice"];
            /**
             * Reason
             * @description Why; stored on the parcel and in the audit log.
             */
            reason: string;
        };
        /**
         * ParcelSize
         * @description What the sender declares; prices and eligible vehicles depend on it. Smallest first.
         * @enum {string}
         */
        ParcelSize: "envelope" | "small" | "medium" | "large";
        /**
         * ParcelSizePricing
         * @description The fee for one parcel size: like the delivery fee, base + pro rata per km, capped.
         */
        "ParcelSizePricing-Input": {
            /**
             * Base Fee Santim
             * @description Fee for road distances up to base_km.
             */
            base_fee_santim: number;
            /** Base Km */
            base_km: number | string;
            /**
             * Per Km Santim
             * @description Charged pro rata for every metre beyond base_km.
             */
            per_km_santim: number;
            /**
             * Max Fee Santim
             * @description Cap on the fee; at least base_fee_santim.
             */
            max_fee_santim: number;
        };
        /**
         * ParcelSizePricing
         * @description The fee for one parcel size: like the delivery fee, base + pro rata per km, capped.
         */
        "ParcelSizePricing-Output": {
            /**
             * Base Fee Santim
             * @description Fee for road distances up to base_km.
             */
            base_fee_santim: number;
            /** Base Km */
            base_km: number;
            /**
             * Per Km Santim
             * @description Charged pro rata for every metre beyond base_km.
             */
            per_km_santim: number;
            /**
             * Max Fee Santim
             * @description Cap on the fee; at least base_fee_santim.
             */
            max_fee_santim: number;
        };
        /** ParcelSizesPricing */
        "ParcelSizesPricing-Input": {
            envelope: components["schemas"]["ParcelSizePricing-Input"];
            small: components["schemas"]["ParcelSizePricing-Input"];
            medium: components["schemas"]["ParcelSizePricing-Input"];
            large: components["schemas"]["ParcelSizePricing-Input"];
        };
        /** ParcelSizesPricing */
        "ParcelSizesPricing-Output": {
            envelope: components["schemas"]["ParcelSizePricing-Output"];
            small: components["schemas"]["ParcelSizePricing-Output"];
            medium: components["schemas"]["ParcelSizePricing-Output"];
            large: components["schemas"]["ParcelSizePricing-Output"];
        };
        /**
         * ParcelStatus
         * @description The parcel lifecycle (``state_machine`` has the allowed moves).
         *
         *     ``delivered``, ``returned``, ``refused_at_pickup``, ``cancelled`` and
         *     ``failed`` are final.
         * @enum {string}
         */
        ParcelStatus: "pending_payment" | "searching_courier" | "courier_assigned" | "courier_at_pickup" | "picked_up" | "on_the_way" | "at_dropoff" | "delivered" | "returning" | "returned" | "refused_at_pickup" | "cancelled" | "failed";
        /** ParcelStatusChangeOut */
        ParcelStatusChangeOut: {
            from_status: components["schemas"]["ParcelStatus"] | null;
            to_status: components["schemas"]["ParcelStatus"];
            actor_role: components["schemas"]["ActorRole"];
            /** Reason */
            reason: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** ParcelSummaryOut */
        ParcelSummaryOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Short Code
             * @example AS-4F7KQ
             */
            short_code: string;
            status: components["schemas"]["ParcelStatus"];
            size: components["schemas"]["ParcelSize"];
            /** Pickup Address Text */
            pickup_address_text: string;
            /** Dropoff Address Text */
            dropoff_address_text: string;
            /** Recipient Name */
            recipient_name: string;
            /** Total Santim */
            total_santim: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * ParcelTrackingOut
         * @description What the recipient's tracking link shows: no names, phones or addresses.
         */
        ParcelTrackingOut: {
            /** Short Code */
            short_code: string;
            status: components["schemas"]["ParcelStatus"];
            size: components["schemas"]["ParcelSize"];
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** ParcelWaitOut */
        ParcelWaitOut: {
            stop: components["schemas"]["WaitStop"];
            /**
             * Courier Id
             * Format: uuid
             */
            courier_id: string;
            /**
             * Arrived At
             * Format: date-time
             */
            arrived_at: string;
            /** Ended At */
            ended_at: string | null;
            /**
             * Extra Min
             * @description Minutes beyond free_wait_min.
             */
            extra_min: number | null;
            /**
             * Wait Fee Santim
             * @description What they would cost; not charged in the MVP.
             */
            wait_fee_santim: number | null;
        };
        /** ParcelsReportOut */
        ParcelsReportOut: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            granularity: components["schemas"]["Granularity"];
            /**
             * Rows
             * @description One per bucket, oldest first, empty ones too.
             */
            rows: components["schemas"]["ParcelsRowOut"][];
            /** @description period_start is from_date. */
            totals: components["schemas"]["ParcelsRowOut"];
        };
        /** ParcelsRowOut */
        ParcelsRowOut: {
            /**
             * Period Start
             * Format: date
             * @description First local day of the bucket.
             */
            period_start: string;
            /**
             * Paid Parcels
             * @description Parcels created in the period whose payment succeeded.
             */
            paid_parcels: number;
            /** Delivered Parcels */
            delivered_parcels: number;
            /**
             * Returned Parcels
             * @description Brought back to the sender.
             */
            returned_parcels: number;
            /**
             * Cancelled Parcels
             * @description Paid, then cancelled by the sender.
             */
            cancelled_parcels: number;
            /**
             * Refused Parcels
             * @description Refused by the courier at pickup.
             */
            refused_parcels: number;
            /**
             * Failed Parcels
             * @description Paid, then failed by an admin.
             */
            failed_parcels: number;
            /**
             * Revenue Santim
             * @description What senders paid for delivered and returned ones.
             */
            revenue_santim: number;
            /**
             * Commission Santim
             * @description The platform's share of that revenue.
             */
            commission_santim: number;
            /**
             * Courier Earning Santim
             * @description The couriers' share of that revenue.
             */
            courier_earning_santim: number;
            /**
             * Cancellation Fee Santim
             * @description Kept by couriers after late cancels and refusals.
             */
            cancellation_fee_santim: number;
        };
        /** PartyBalanceOut */
        PartyBalanceOut: {
            party_type: components["schemas"]["PayoutPartyType"];
            /**
             * Party Id
             * Format: uuid
             */
            party_id: string;
            /** Name */
            name: string;
            /**
             * Balance Santim
             * @description What the platform owes the party (ledger balance).
             */
            balance_santim: number;
            /**
             * Requested Santim
             * @description Reserved by payouts still requested.
             */
            requested_santim: number;
            /**
             * Available Santim
             * @description balance - requested: what a new payout may take.
             */
            available_santim: number;
            /**
             * Pending Santim
             * @description Part of available_santim the party cannot withdraw yet: recent earnings, and orders under a complaint or refund.
             */
            pending_santim: number;
            /** @description Where to send the money; null if the party has not entered one. */
            payout_account: components["schemas"]["PayoutAccountOut"] | null;
        };
        /** PaymentInitiateIn */
        PaymentInitiateIn: {
            /**
             * Checkout Group Id
             * @description From POST /checkout/place. Give this or parcel_id.
             */
            checkout_group_id?: string | null;
            /**
             * Parcel Id
             * @description A parcel of yours in pending_payment (AdamaGo Send).
             */
            parcel_id?: string | null;
            /**
             * @description web: the provider sends the customer to the website's return page. app: the customer stays on the provider's receipt and closes it to be back in the app. An attempt that is already open keeps its own.
             * @default web
             */
            return_to: components["schemas"]["ReturnTo"];
        };
        /** PaymentInitiateOut */
        PaymentInitiateOut: {
            /**
             * Payment Id
             * Format: uuid
             */
            payment_id: string;
            /**
             * Checkout Group Id
             * @description Null for a parcel payment.
             */
            checkout_group_id: string | null;
            /**
             * Parcel Id
             * @description Null for a checkout payment.
             */
            parcel_id?: string | null;
            provider: components["schemas"]["PaymentProviderName"];
            /** Tx Ref */
            tx_ref: string;
            status: components["schemas"]["PaymentStatus"];
            /** Amount Santim */
            amount_santim: number;
            /** Currency */
            currency: string;
            /**
             * Checkout Url
             * @description Open in a browser. Afterwards poll GET /payments/{id}/status: returning from the checkout page proves nothing.
             */
            checkout_url: string;
        };
        /**
         * PaymentMethod
         * @description Digital payment methods only: there is no cash on delivery.
         * @enum {string}
         */
        PaymentMethod: "telebirr" | "cbe_birr" | "chapa";
        /**
         * PaymentProviderName
         * @enum {string}
         */
        PaymentProviderName: "chapa" | "telebirr" | "fake";
        /**
         * PaymentStatus
         * @description ``initiated``: checkout URL handed out. ``pending``: the provider has it but no
         *     final answer yet (also: a success with the wrong amount, held for review with
         *     ``amount_mismatch``). ``succeeded`` and the refund states are settled.
         * @enum {string}
         */
        PaymentStatus: "initiated" | "pending" | "succeeded" | "failed" | "cancelled" | "refunded" | "partially_refunded";
        /** PaymentStatusOut */
        PaymentStatusOut: {
            /**
             * Payment Id
             * Format: uuid
             */
            payment_id: string;
            /**
             * Checkout Group Id
             * @description Null for a parcel payment.
             */
            checkout_group_id: string | null;
            /**
             * Parcel Id
             * @description Null for a checkout payment.
             */
            parcel_id?: string | null;
            provider: components["schemas"]["PaymentProviderName"];
            status: components["schemas"]["PaymentStatus"];
            /**
             * Is Final
             * @description True once the status will not change by itself.
             */
            is_final: boolean;
            /** Amount Santim */
            amount_santim: number;
            /** Currency */
            currency: string;
            /** Paid At */
            paid_at: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** PayoutAccountChangeIn */
        PayoutAccountChangeIn: {
            method: components["schemas"]["PayoutMethod"];
            /**
             * Account Holder Name
             * @description The name the bank account or Telebirr wallet is registered to.
             */
            account_holder_name: string;
            /**
             * Bank Name
             * @description bank_transfer only, required for it.
             * @example Commercial Bank of Ethiopia
             */
            bank_name?: string | null;
            /**
             * Account Number
             * @description bank_transfer only, required for it: 6 to 30 digits, no spaces.
             */
            account_number?: string | null;
            /**
             * Telebirr Phone
             * @description telebirr only, required for it: an Ethiopian mobile number, stored as +2519xxxxxxxx (422 INVALID_PHONE otherwise).
             */
            telebirr_phone?: string | null;
            /**
             * Otp Code
             * @description The code from the account's ``/otp`` endpoint. Required once the courier or merchant was approved or has earned money (409 PAYOUT_OTP_REQUIRED).
             */
            otp_code?: string | null;
        };
        /** PayoutAccountChangeOut */
        PayoutAccountChangeOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            party_type: components["schemas"]["PayoutPartyType"];
            /**
             * Party Id
             * Format: uuid
             */
            party_id: string;
            /** Party Name */
            party_name: string | null;
            event: components["schemas"]["PayoutAccountEvent"];
            /**
             * Before
             * @description The account before, its number masked.
             */
            before: string | null;
            /** After */
            after: string;
            /** Reason */
            reason: string | null;
            /**
             * By
             * @description The name, or masked phone, of who did it.
             */
            by: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * PayoutAccountEvent
         * @enum {string}
         */
        PayoutAccountEvent: "added" | "changed" | "name_approved";
        /** PayoutAccountOut */
        PayoutAccountOut: {
            method: components["schemas"]["PayoutMethod"];
            /** Account Holder Name */
            account_holder_name: string;
            /** Bank Name */
            bank_name: string | null;
            /** Account Number */
            account_number: string | null;
            /** Telebirr Phone */
            telebirr_phone: string | null;
            /**
             * Updated At
             * Format: date-time
             * @description When it was last entered or changed.
             */
            updated_at: string;
            /**
             * Verified
             * @description The holder's name matches expected_name, or an admin accepted it. Withdrawals and the weekly payout need it.
             */
            verified: boolean;
            /**
             * Expected Name
             * @description The courier's name, or the merchant's business name.
             */
            expected_name: string;
            /**
             * Withdrawals Blocked Until
             * @description Set for 24 hours after a change; null when withdrawals are not paused.
             */
            withdrawals_blocked_until: string | null;
        };
        /** PayoutBatchOut */
        PayoutBatchOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Run Date
             * Format: date
             * @description The Monday it ran for.
             */
            run_date: string;
            /**
             * Finished At
             * @description Null while it runs.
             */
            finished_at: string | null;
            /** Payout Count */
            payout_count: number;
            /** Total Santim */
            total_santim: number;
            /**
             * Open Count
             * @description Still requested or being sent.
             */
            open_count: number;
            /** Failed Count */
            failed_count: number;
        };
        /** PayoutCreateIn */
        PayoutCreateIn: {
            party_type: components["schemas"]["PayoutPartyType"];
            /**
             * Party Id
             * Format: uuid
             * @description merchants.id or couriers.id, as party_type says.
             */
            party_id: string;
            /** Amount Santim */
            amount_santim: number;
            /**
             * Period Start
             * Format: date
             */
            period_start: string;
            /**
             * Period End
             * Format: date
             */
            period_end: string;
            /** Note */
            note?: string | null;
        };
        /** PayoutFailIn */
        PayoutFailIn: {
            /**
             * Reason
             * @description For finance; the payee is only told that it failed.
             */
            reason: string;
        };
        /** PayoutHistoryOut */
        PayoutHistoryOut: {
            from_status: components["schemas"]["PayoutStatus"] | null;
            to_status: components["schemas"]["PayoutStatus"];
            /**
             * By
             * @description Who did it; null for the system.
             */
            by: string | null;
            /** Note */
            note: string | null;
            /**
             * At
             * Format: date-time
             */
            at: string;
        };
        /**
         * PayoutKind
         * @description Who asked for the payout.
         * @enum {string}
         */
        PayoutKind: "admin" | "on_demand" | "weekly";
        /** PayoutMarkPaidIn */
        PayoutMarkPaidIn: {
            method: components["schemas"]["PayoutMethod"];
            /**
             * Reference
             * @description The bank or Telebirr transaction reference.
             */
            reference: string;
        };
        /**
         * PayoutMethod
         * @description How the money is sent.
         * @enum {string}
         */
        PayoutMethod: "bank_transfer" | "telebirr";
        /**
         * PayoutOptionsOut
         * @description What a payout account may be.
         */
        PayoutOptionsOut: {
            /**
             * Telebirr
             * @description False: money cannot be sent to Telebirr now.
             */
            telebirr: boolean;
            /**
             * Banks
             * @description The banks to choose from, for bank_name. Null: any bank may be typed.
             */
            banks: string[] | null;
        };
        /** PayoutOut */
        PayoutOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            party_type: components["schemas"]["PayoutPartyType"];
            /**
             * Party Id
             * Format: uuid
             */
            party_id: string;
            /**
             * Party Name
             * @description The merchant's or courier's name; set in lists.
             */
            party_name?: string | null;
            /** @description The party's payout account as it is now; set in lists and on the detail. Null if they have not entered one. */
            payout_account?: components["schemas"]["PayoutAccountOut"] | null;
            kind: components["schemas"]["PayoutKind"];
            /**
             * Batch Id
             * @description The weekly run it belongs to.
             */
            batch_id: string | null;
            /**
             * Provider
             * @description manual: finance sends the money. chapa: Chapa does.
             */
            provider: string;
            /**
             * Provider Status
             * @description An automatic provider's last word, such as pending, blocked or auth_needed; or low_balance, exceeds_balance (both wait), not_found or amount_mismatch.
             */
            provider_status: string | null;
            /** Amount Santim */
            amount_santim: number;
            /**
             * Fee Santim
             * @description Kept by the platform out of amount_santim.
             */
            fee_santim: number;
            /**
             * Send Santim
             * @description What the party receives: amount - fee.
             */
            send_santim: number;
            /** @description Where to send this payout: the account when it was requested. Null for older payouts and parties without an account. */
            to_method: components["schemas"]["PayoutMethod"] | null;
            /** To Holder Name */
            to_holder_name: string | null;
            /** To Bank Name */
            to_bank_name: string | null;
            /**
             * To Account
             * @description Bank account number or Telebirr phone.
             */
            to_account: string | null;
            /**
             * Period Start
             * Format: date
             */
            period_start: string;
            /**
             * Period End
             * Format: date
             */
            period_end: string;
            status: components["schemas"]["PayoutStatus"];
            method: components["schemas"]["PayoutMethod"] | null;
            /** Reference */
            reference: string | null;
            /** Note */
            note: string | null;
            /**
             * Created By Admin Id
             * @description Set for kind admin only.
             */
            created_by_admin_id: string | null;
            /** Paid By Admin Id */
            paid_by_admin_id: string | null;
            /** Processing At */
            processing_at: string | null;
            /** Paid At */
            paid_at: string | null;
            /** Failed At */
            failed_at: string | null;
            /** Failure Reason */
            failure_reason: string | null;
            /** Cancelled At */
            cancelled_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * History
             * @description Oldest first; set on the detail only.
             */
            history?: components["schemas"]["PayoutHistoryOut"][] | null;
        };
        /**
         * PayoutPartyType
         * @enum {string}
         */
        PayoutPartyType: "merchant" | "courier";
        /** PayoutPreferencesIn */
        PayoutPreferencesIn: {
            /** Auto Weekly Payout */
            auto_weekly_payout: boolean;
        };
        /**
         * PayoutStatus
         * @description requested -> processing -> paid | failed; requested -> paid | failed | cancelled.
         * @enum {string}
         */
        PayoutStatus: "requested" | "paid" | "cancelled" | "processing" | "failed";
        /**
         * PayoutSummaryOut
         * @description Everything the payout screen shows but the history.
         */
        PayoutSummaryOut: {
            /**
             * Available Santim
             * @description What can be withdrawn. Never negative.
             */
            available_santim: number;
            /**
             * Pending Santim
             * @description Earned less than settlement_hold_days ago, or from an order under a complaint or refund.
             */
            pending_santim: number;
            /**
             * Requested Santim
             * @description In payouts requested or being sent.
             */
            requested_santim: number;
            /** Settlement Hold Days */
            settlement_hold_days: number;
            /** Min Withdrawal Santim */
            min_withdrawal_santim: number;
            /**
             * Withdrawal Fee Santim
             * @description Taken out of each withdrawal.
             */
            withdrawal_fee_santim: number;
            /** Max Withdrawals Per Day */
            max_withdrawals_per_day: number;
            /** Withdrawals Left Today */
            withdrawals_left_today: number;
            /** Auto Weekly Payout */
            auto_weekly_payout: boolean;
            /**
             * Next Auto Payout At
             * @description Null when it is switched off.
             */
            next_auto_payout_at: string | null;
            payout_account: components["schemas"]["PayoutAccountOut"] | null;
            /** Account Change Needs Otp */
            account_change_needs_otp: boolean;
            /** @description Null when a withdrawal is possible. */
            blocked: components["schemas"]["WithdrawalBlock"] | null;
        };
        /**
         * Permission
         * @enum {string}
         */
        Permission: "overview.view" | "merchants.view" | "merchants.approve" | "couriers.view" | "couriers.approve" | "customers.view" | "customers.manage" | "orders.view" | "orders.manage" | "complaints.manage" | "finance.view" | "finance.payout" | "settings.edit" | "reports.view" | "audit.view" | "admins.manage";
        /** PhoneOtpRequestIn */
        PhoneOtpRequestIn: {
            /**
             * Phone
             * @example 0911234567
             */
            phone: string;
        };
        /** PhoneOtpVerifyIn */
        PhoneOtpVerifyIn: {
            /**
             * Phone
             * @example 0911234567
             */
            phone: string;
            /** Code */
            code: string;
        };
        /** PickedUpIn */
        PickedUpIn: {
            /**
             * Pickup Code
             * @description The 4-digit code the sender reads out.
             */
            pickup_code: string;
            /**
             * Photo Key
             * @description A confirmed parcel_courier_photo of the parcel.
             */
            photo_key: string;
        };
        /** PickupDetailsIn */
        PickupDetailsIn: {
            /** Address Text */
            address_text: string;
            /** Landmark */
            landmark?: string | null;
            /** Instructions */
            instructions?: string | null;
            /**
             * Contact Name
             * @description Who hands the parcel to the courier.
             */
            contact_name: string;
            /**
             * Contact Phone
             * @example 0911234567
             */
            contact_phone: string;
        };
        /**
         * PlaceIn
         * @description No amounts are accepted: the server places exactly what it quoted.
         */
        PlaceIn: {
            /**
             * Quote Id
             * Format: uuid
             */
            quote_id: string;
            payment_method: components["schemas"]["PaymentMethod"];
        };
        /** PlaceOut */
        PlaceOut: {
            /**
             * Checkout Group Id
             * Format: uuid
             */
            checkout_group_id: string;
            status: components["schemas"]["CheckoutGroupStatus"];
            payment_method: components["schemas"]["PaymentMethod"];
            /** Promo Code */
            promo_code: string | null;
            /** Discount Santim */
            discount_santim: number;
            /**
             * Total Santim
             * @description Sum of the orders' totals: what the customer pays.
             */
            total_santim: number;
            /** Orders */
            orders: components["schemas"]["OrderOut"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** PlaceSearchOut */
        PlaceSearchOut: {
            /**
             * Items
             * @description At most 8; the places we deliver to first.
             */
            items: components["schemas"]["FoundPlaceOut"][];
            /**
             * Attribution
             * @description Credit to show under the results when some come from an outside provider.
             */
            attribution: string | null;
        };
        /**
         * PlaceSource
         * @enum {string}
         */
        PlaceSource: "landmark" | "saved_address" | "recent" | "geocoder";
        /** PlatformSettingsOut */
        PlatformSettingsOut: {
            /**
             * Commission Rate Bps
             * @description Platform commission on the order subtotal, in basis points (1000 = 10 %).
             */
            commission_rate_bps: number;
            /**
             * Delivery Base Fee Santim
             * @description Delivery fee for distances up to delivery_base_km.
             */
            delivery_base_fee_santim: number;
            /** Delivery Base Km */
            delivery_base_km: number;
            /**
             * Delivery Per Km Santim
             * @description Charged pro rata for every metre beyond delivery_base_km.
             */
            delivery_per_km_santim: number;
            /**
             * Delivery Max Fee Santim
             * @description Cap on the delivery fee; at least delivery_base_fee_santim.
             */
            delivery_max_fee_santim: number;
            /** Service Fee Santim */
            service_fee_santim: number;
            /**
             * Courier Share Bps
             * @description Courier's share of the delivery fee, in basis points (8000 = 80 %).
             */
            courier_share_bps: number;
            /** Merchant Accept Timeout Sec */
            merchant_accept_timeout_sec: number;
            /** Courier Offer Timeout Sec */
            courier_offer_timeout_sec: number;
            /** Max Delivery Distance Km */
            max_delivery_distance_km: number;
            /** Min Order Santim */
            min_order_santim: number;
            /** Allow Prescription Products */
            allow_prescription_products: boolean;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            parcels: components["schemas"]["ParcelSettingsValues-Output"];
            withdrawals: components["schemas"]["WithdrawalSettingsValues"];
            /**
             * Version
             * @description Orders store the version they were priced with.
             */
            version: number;
            /**
             * Created At
             * Format: date-time
             * @description When this version took effect.
             */
            created_at: string;
            /**
             * Created By User Id
             * @description The admin who saved this version; null for the initial defaults.
             */
            created_by_user_id: string | null;
        };
        /**
         * PlatformSettingsValues
         * @description Every admin-configurable setting.
         *
         *     Also the ``PUT /admin/settings`` body, where every field is required.
         */
        PlatformSettingsValues: {
            /**
             * Commission Rate Bps
             * @description Platform commission on the order subtotal, in basis points (1000 = 10 %).
             */
            commission_rate_bps: number;
            /**
             * Delivery Base Fee Santim
             * @description Delivery fee for distances up to delivery_base_km.
             */
            delivery_base_fee_santim: number;
            /** Delivery Base Km */
            delivery_base_km: number | string;
            /**
             * Delivery Per Km Santim
             * @description Charged pro rata for every metre beyond delivery_base_km.
             */
            delivery_per_km_santim: number;
            /**
             * Delivery Max Fee Santim
             * @description Cap on the delivery fee; at least delivery_base_fee_santim.
             */
            delivery_max_fee_santim: number;
            /** Service Fee Santim */
            service_fee_santim: number;
            /**
             * Courier Share Bps
             * @description Courier's share of the delivery fee, in basis points (8000 = 80 %).
             */
            courier_share_bps: number;
            /** Merchant Accept Timeout Sec */
            merchant_accept_timeout_sec: number;
            /** Courier Offer Timeout Sec */
            courier_offer_timeout_sec: number;
            /** Max Delivery Distance Km */
            max_delivery_distance_km: number | string;
            /** Min Order Santim */
            min_order_santim: number;
            /** Allow Prescription Products */
            allow_prescription_products: boolean;
        };
        /** PresignIn */
        PresignIn: {
            purpose: components["schemas"]["UploadPurpose"];
            /**
             * Content Type
             * @description image/jpeg, image/png, image/webp; application/pdf for documents only.
             * @example image/jpeg
             */
            content_type: string;
            /**
             * Size
             * @description Exact size in bytes. Images up to 5 MB, PDFs up to 10 MB.
             */
            size: number;
            /**
             * Thumbnail Size
             * @description Exact size in bytes of a small copy of the image, of the same content type, to upload as well; up to 300 KB. Only for product images, logos and covers.
             */
            thumbnail_size?: number | null;
        };
        /** PresignOut */
        PresignOut: {
            /**
             * Upload Url
             * @description PUT the file here before it expires.
             */
            upload_url: string;
            /**
             * Object Key
             * @description Send this to /uploads/confirm, then attach it.
             */
            object_key: string;
            /**
             * Method
             * @default PUT
             */
            method: string;
            /**
             * Headers
             * @description Headers the PUT must send.
             */
            headers: {
                [key: string]: string;
            };
            /**
             * Thumbnail Upload Url
             * @description PUT the small copy here, with the same headers. Null without thumbnail_size.
             */
            thumbnail_upload_url: string | null;
            /**
             * Expires In
             * @description Seconds until the URLs expire.
             */
            expires_in: number;
        };
        /** ProductCreateIn */
        ProductCreateIn: {
            /**
             * Section Id
             * Format: uuid
             */
            section_id: string;
            /** Platform Category Id */
            platform_category_id?: string | null;
            /**
             * Name
             * @example Classic Beef Burger
             */
            name: string;
            /** Description */
            description?: string | null;
            /**
             * Price Santim
             * @description Integer santim (1 ETB = 100 santim).
             * @example 25000
             */
            price_santim: number;
            /**
             * Image Keys
             * @description object_keys of confirmed product_image uploads, in display order.
             */
            image_keys?: string[];
            /** @description Shown when there is no photo; null picks one automatically. */
            icon_key?: components["schemas"]["IconKey"] | null;
            /**
             * Is Available
             * @default true
             */
            is_available: boolean;
            /** Stock Qty */
            stock_qty?: number | null;
            /**
             * Requires Prescription
             * @default false
             */
            requires_prescription: boolean;
            /**
             * Is Active
             * @default true
             */
            is_active: boolean;
            /**
             * Sort Order
             * @description Lower comes first.
             * @default 0
             */
            sort_order: number;
        };
        /**
         * ProductDetailOut
         * @description One product for its own page (shared links), with the merchant selling it.
         */
        ProductDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Section Id
             * Format: uuid
             */
            section_id: string;
            /** Platform Category Id */
            platform_category_id: string | null;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /**
             * Price Santim
             * @description Integer santim (1 ETB = 100 santim).
             */
            price_santim: number;
            /** Image Urls */
            image_urls: string[];
            /**
             * Thumbnail Url
             * @description The first photo, small, for lists; the photo itself if it has no small copy.
             */
            thumbnail_url: string | null;
            /** @description Icon to show when the product has no photo. */
            icon_key: components["schemas"]["IconKey"];
            /** Requires Prescription */
            requires_prescription: boolean;
            /**
             * Option Groups
             * @description Only available options are listed.
             */
            option_groups: components["schemas"]["OptionGroupOut"][];
            merchant: components["schemas"]["ProductMerchantOut"];
        };
        /** ProductHitOut */
        ProductHitOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Price Santim */
            price_santim: number;
            /** Image Urls */
            image_urls: string[];
            /**
             * Thumbnail Url
             * @description The first photo, small, for lists; the photo itself if it has no small copy.
             */
            thumbnail_url: string | null;
            /** @description Icon to show when the product has no photo. */
            icon_key: components["schemas"]["IconKey"];
            /** Requires Prescription */
            requires_prescription: boolean;
            merchant: components["schemas"]["MerchantRefOut"];
        };
        /** ProductImportIn */
        ProductImportIn: {
            /** Rows */
            rows: components["schemas"]["ProductImportRowIn"][];
        };
        /** ProductImportOut */
        ProductImportOut: {
            /** Created Count */
            created_count: number;
            /**
             * Product Ids
             * @description In the order of the rows.
             */
            product_ids: string[];
            /** Sections Created */
            sections_created: components["schemas"]["SectionOut"][];
        };
        /**
         * ProductImportRowIn
         * @description One product. ``section`` is a section name: an existing one (any case) or a new one.
         */
        ProductImportRowIn: {
            /**
             * Section
             * @example Burgers
             */
            section: string;
            /** Name */
            name: string;
            /** Description */
            description?: string | null;
            /**
             * Price Santim
             * @description Integer santim (1 ETB = 100 santim).
             */
            price_santim: number;
            /** Stock Qty */
            stock_qty?: number | null;
            /**
             * Is Available
             * @default true
             */
            is_available: boolean;
            /**
             * Requires Prescription
             * @default false
             */
            requires_prescription: boolean;
            /**
             * Platform Category
             * @description Slug of an active category for this kind of merchant.
             */
            platform_category?: string | null;
            /**
             * Sort Order
             * @description Lower comes first.
             * @default 0
             */
            sort_order: number;
        };
        /** ProductMerchantOut */
        ProductMerchantOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Slug */
            slug: string | null;
            /** Name */
            name: string;
            category: components["schemas"]["MerchantCategory"];
            /** Logo Url */
            logo_url: string | null;
            /** Is Open Now */
            is_open_now: boolean;
        };
        /** ProductOut */
        ProductOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /**
             * Section Id
             * Format: uuid
             */
            section_id: string;
            /** Platform Category Id */
            platform_category_id: string | null;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Price Santim */
            price_santim: number;
            /** Image Keys */
            image_keys: string[];
            /** Image Urls */
            image_urls: string[];
            /**
             * Thumbnail Url
             * @description The first photo, small, for lists; the photo itself if it has no small copy.
             */
            thumbnail_url: string | null;
            /** @description Icon to show when the product has no photo. */
            icon_key: components["schemas"]["IconKey"];
            /** @description The automatic icon, from the name, section and category. */
            suggested_icon_key: components["schemas"]["IconKey"];
            /**
             * Icon Is Auto
             * @description True: icon_key is the automatic one; false: the merchant chose it.
             */
            icon_is_auto: boolean;
            /** Is Available */
            is_available: boolean;
            /** Stock Qty */
            stock_qty: number | null;
            /** Requires Prescription */
            requires_prescription: boolean;
            /** Is Active */
            is_active: boolean;
            /** Sort Order */
            sort_order: number;
            /**
             * Option Groups
             * @description By sort_order, with every option.
             */
            option_groups: components["schemas"]["OptionGroupOut"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** ProductPageOut */
        ProductPageOut: {
            /** Items */
            items: components["schemas"]["PublicProductOut"][];
            /**
             * Next Cursor
             * @description Pass as cursor for the next page; null at the end.
             */
            next_cursor: string | null;
        };
        /** ProductUpdateIn */
        ProductUpdateIn: {
            /** Section Id */
            section_id?: string | null;
            /**
             * Platform Category Id
             * @description Null removes it.
             */
            platform_category_id?: string | null;
            /** Name */
            name?: string | null;
            /**
             * Description
             * @description Null removes it.
             */
            description?: string | null;
            /** Price Santim */
            price_santim?: number | null;
            /**
             * Image Keys
             * @description Replaces the whole list.
             */
            image_keys?: string[] | null;
            /** @description Null goes back to the automatic icon. */
            icon_key?: components["schemas"]["IconKey"] | null;
            /** Is Available */
            is_available?: boolean | null;
            /**
             * Stock Qty
             * @description Null stops stock tracking.
             */
            stock_qty?: number | null;
            /** Requires Prescription */
            requires_prescription?: boolean | null;
            /** Is Active */
            is_active?: boolean | null;
            /** Sort Order */
            sort_order?: number | null;
        };
        /** ProfileOut */
        ProfileOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Phone
             * @description Null until a Google sign-up verifies a phone.
             */
            phone: string | null;
            /** Phone Verified */
            phone_verified: boolean;
            role: components["schemas"]["UserRole"];
            status: components["schemas"]["UserStatus"];
            /** Full Name */
            full_name: string | null;
            /** Email */
            email: string | null;
            preferred_language: components["schemas"]["Language"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * ProfileUpdateIn
         * @description Only the fields sent are changed. The phone cannot be changed here.
         */
        ProfileUpdateIn: {
            /** Full Name */
            full_name?: string | null;
            /**
             * Email
             * @description Send null to remove the email.
             */
            email?: string | null;
            preferred_language?: components["schemas"]["Language"] | null;
        };
        /** PromoCodeCreateIn */
        PromoCodeCreateIn: {
            discount_type: components["schemas"]["DiscountType"];
            /**
             * Discount Value
             * @description percent: basis points of the subtotal (1000 = 10 %, at most 10000); fixed: santim.
             */
            discount_value: number;
            /**
             * Max Discount Santim
             * @description Cap on one checkout's discount. Null: no cap.
             */
            max_discount_santim?: number | null;
            /**
             * Min Subtotal Santim
             * @description Minimum item subtotal.
             * @default 0
             */
            min_subtotal_santim: number;
            /**
             * Valid From
             * Format: date-time
             */
            valid_from: string;
            /**
             * Valid To
             * @description Null: no end.
             */
            valid_to?: string | null;
            /**
             * Usage Limit
             * @description Redemptions across all customers. Null: unlimited.
             */
            usage_limit?: number | null;
            /**
             * Per User Limit
             * @description Redemptions per customer. Null: unlimited.
             */
            per_user_limit?: number | null;
            /**
             * Is Active
             * @default true
             */
            is_active: boolean;
            /**
             * Code
             * @description Letters, digits, '-' and '_'; stored upper case.
             */
            code: string;
        };
        /** PromoCodeOut */
        PromoCodeOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Code */
            code: string;
            discount_type: components["schemas"]["DiscountType"];
            /** Discount Value */
            discount_value: number;
            /** Max Discount Santim */
            max_discount_santim: number | null;
            /** Min Subtotal Santim */
            min_subtotal_santim: number;
            /**
             * Valid From
             * Format: date-time
             */
            valid_from: string;
            /** Valid To */
            valid_to: string | null;
            /** Usage Limit */
            usage_limit: number | null;
            /** Per User Limit */
            per_user_limit: number | null;
            /** Is Active */
            is_active: boolean;
            /**
             * Used Count
             * @description Checkouts that used the code and are not cancelled.
             */
            used_count: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * PromoCodeUpdateIn
         * @description Only the fields sent change; the code itself cannot. Send null to clear a nullable field.
         */
        PromoCodeUpdateIn: {
            discount_type?: components["schemas"]["DiscountType"] | null;
            /** Discount Value */
            discount_value?: number | null;
            /** Max Discount Santim */
            max_discount_santim?: number | null;
            /** Min Subtotal Santim */
            min_subtotal_santim?: number | null;
            /** Valid From */
            valid_from?: string | null;
            /** Valid To */
            valid_to?: string | null;
            /** Usage Limit */
            usage_limit?: number | null;
            /** Per User Limit */
            per_user_limit?: number | null;
            /** Is Active */
            is_active?: boolean | null;
        };
        /** PublicProductOut */
        PublicProductOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Section Id
             * Format: uuid
             */
            section_id: string;
            /** Platform Category Id */
            platform_category_id: string | null;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /**
             * Price Santim
             * @description Integer santim (1 ETB = 100 santim).
             */
            price_santim: number;
            /** Image Urls */
            image_urls: string[];
            /**
             * Thumbnail Url
             * @description The first photo, small, for lists; the photo itself if it has no small copy.
             */
            thumbnail_url: string | null;
            /** @description Icon to show when the product has no photo. */
            icon_key: components["schemas"]["IconKey"];
            /** Requires Prescription */
            requires_prescription: boolean;
            /**
             * Option Groups
             * @description Only available options are listed.
             */
            option_groups: components["schemas"]["OptionGroupOut"][];
        };
        /** PublicSectionOut */
        PublicSectionOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Product Count
             * @description Products customers can see in this section.
             */
            product_count: number;
            /**
             * Products
             * @description The first page, for the first section only; empty for the others. Load more with GET /merchants/{id_or_slug}/products?section_id=...
             */
            products: components["schemas"]["PublicProductOut"][];
            /**
             * Next Cursor
             * @description Cursor of the next page of this section's products, if any were loaded.
             */
            next_cursor: string | null;
        };
        /**
         * QuoteGroupOut
         * @description One merchant's part of the checkout: it becomes one order.
         */
        QuoteGroupOut: {
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /** Merchant Name */
            merchant_name: string;
            /**
             * Distance M
             * @description Road distance (straight line x 1.3) the fee is based on.
             */
            distance_m: number;
            /** Subtotal Santim */
            subtotal_santim: number;
            /** Delivery Fee Santim */
            delivery_fee_santim: number;
            /** Service Fee Santim */
            service_fee_santim: number;
            /**
             * Discount Santim
             * @description This order's share of the promo discount.
             */
            discount_santim: number;
            /**
             * Total Santim
             * @description subtotal + delivery_fee + service_fee - discount.
             */
            total_santim: number;
        };
        /** QuoteIn */
        QuoteIn: {
            /**
             * Address Id
             * Format: uuid
             * @description One of the customer's saved addresses.
             */
            address_id: string;
            /**
             * Promo Code
             * @description Matched case-insensitively.
             */
            promo_code?: string | null;
        };
        /** QuoteOut */
        QuoteOut: {
            /**
             * Quote Id
             * Format: uuid
             */
            quote_id: string;
            /**
             * Expires At
             * Format: date-time
             * @description Place the order before this, or quote again.
             */
            expires_at: string;
            /**
             * Address Id
             * Format: uuid
             */
            address_id: string;
            /** Promo Code */
            promo_code: string | null;
            /** Settings Version */
            settings_version: number;
            /**
             * Groups
             * @description In the order the merchants entered the cart.
             */
            groups: components["schemas"]["QuoteGroupOut"][];
            /** Subtotal Santim */
            subtotal_santim: number;
            /** Delivery Fee Santim */
            delivery_fee_santim: number;
            /** Service Fee Santim */
            service_fee_santim: number;
            /** Discount Santim */
            discount_santim: number;
            /**
             * Total Santim
             * @description What the customer pays.
             */
            total_santim: number;
        };
        /** ReadinessChecks */
        ReadinessChecks: {
            /**
             * Database
             * @enum {string}
             */
            database: "ok" | "error";
            /**
             * Redis
             * @enum {string}
             */
            redis: "ok" | "error";
        };
        /** ReadinessResponse */
        ReadinessResponse: {
            /**
             * Status
             * @constant
             */
            status: "ready";
            checks: components["schemas"]["ReadinessChecks"];
        };
        /** ReassignIn */
        ReassignIn: {
            /**
             * Courier Id
             * @description Assign this approved, online, free courier; null to search automatically.
             */
            courier_id: string | null;
            /**
             * Reason
             * @description Why; kept in the audit log.
             */
            reason: string;
        };
        /** RefreshIn */
        RefreshIn: {
            /** Refresh Token */
            refresh_token: string;
        };
        /**
         * RefundChoice
         * @enum {string}
         */
        RefundChoice: "full" | "partial" | "none";
        /** RefundMarkProcessedIn */
        RefundMarkProcessedIn: {
            /**
             * Provider Reference
             * @description The provider's or bank's reference for the money sent back.
             * @example CHAPA-RF-12345
             */
            provider_reference: string;
            /**
             * Note
             * @description How it was refunded; kept in the audit log.
             */
            note: string;
        };
        /** RefundOut */
        RefundOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Payment Id
             * Format: uuid
             */
            payment_id: string;
            /** Order Id */
            order_id: string | null;
            /** Parcel Id */
            parcel_id?: string | null;
            /** Amount Santim */
            amount_santim: number;
            /** Reason */
            reason: string;
            status: components["schemas"]["RefundStatus"];
            /** Provider Reference */
            provider_reference: string | null;
            /**
             * Provider Status
             * @description The provider's own status, e.g. Chapa's pending, success or failed.
             */
            provider_status?: string | null;
            /** Failure Reason */
            failure_reason: string | null;
            /** Processed At */
            processed_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * RefundStatus
         * @description ``requested``: waiting to be sent, or the provider is working on it
         *     (``Refund.provider_status``). ``failed``: the provider refused it or could not complete it;
         *     the customer is still owed the money, so an admin refunds by hand.
         * @enum {string}
         */
        RefundStatus: "requested" | "processed" | "failed" | "manual_required";
        /**
         * RefusalReason
         * @description Why the courier refused the parcel at the pickup point.
         * @enum {string}
         */
        RefusalReason: "PROHIBITED" | "TOO_LARGE" | "NOT_AS_DESCRIBED" | "SENDER_ABSENT";
        /** RefuseIn */
        RefuseIn: {
            reason: components["schemas"]["RefusalReason"];
            /**
             * Photo Key
             * @description A confirmed parcel_courier_photo upload of the caller.
             */
            photo_key?: string | null;
        };
        /**
         * RejectReasonCode
         * @description Why a merchant rejects an order; stored as the order's ``cancel_reason``.
         * @enum {string}
         */
        RejectReasonCode: "OUT_OF_STOCK" | "CLOSING" | "TOO_BUSY" | "OTHER";
        /** RelayOut */
        RelayOut: {
            /**
             * Object Key
             * @description The key the file was stored under; confirm it next.
             */
            object_key: string;
        };
        /**
         * ReportKind
         * @enum {string}
         */
        ReportKind: "sales" | "merchants" | "couriers" | "cancellations" | "commission" | "settlement";
        /**
         * ReturnTo
         * @description Where the customer goes after paying.
         * @enum {string}
         */
        ReturnTo: "web" | "app";
        /**
         * ReverseOut
         * @description ``name`` and ``source`` are null when nothing is known about the point.
         */
        ReverseOut: {
            /** Name */
            name: string | null;
            source: components["schemas"]["ReverseSource"] | null;
            /**
             * Distance M
             * @description To the landmark; null for an area.
             */
            distance_m: number | null;
        };
        /**
         * ReverseSource
         * @enum {string}
         */
        ReverseSource: "landmark" | "area";
        /** ReviewCreateIn */
        ReviewCreateIn: {
            /** @description Rate the order's merchant or its courier. */
            target: components["schemas"]["ReviewTarget"];
            /** Rating */
            rating: number;
            /** Comment */
            comment?: string | null;
        };
        /** ReviewOut */
        ReviewOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Order Id
             * Format: uuid
             */
            order_id: string;
            target: components["schemas"]["ReviewTarget"];
            /** Merchant Id */
            merchant_id: string | null;
            /** Courier Id */
            courier_id: string | null;
            /** Rating */
            rating: number;
            /** Comment */
            comment: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Target Rating Avg
             * @description The merchant's or courier's average rating including this review.
             */
            target_rating_avg: string;
            /** Target Rating Count */
            target_rating_count: number;
        };
        /**
         * ReviewTarget
         * @enum {string}
         */
        ReviewTarget: "merchant" | "courier";
        /** SalesReportOut */
        SalesReportOut: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            granularity: components["schemas"]["Granularity"];
            /**
             * Rows
             * @description One per bucket, oldest first, empty ones too.
             */
            rows: components["schemas"]["SalesRowOut"][];
            /** @description period_start is from_date. */
            totals: components["schemas"]["SalesRowOut"];
        };
        /** SalesRowOut */
        SalesRowOut: {
            /**
             * Period Start
             * Format: date
             * @description First day of the bucket; the first and last buckets may be partial.
             */
            period_start: string;
            /**
             * Paid Orders
             * @description Orders placed in the period whose payment succeeded.
             */
            paid_orders: number;
            /** Delivered Orders */
            delivered_orders: number;
            /**
             * Cancelled Orders
             * @description Paid orders cancelled, rejected or failed.
             */
            cancelled_orders: number;
            /**
             * Gmv Santim
             * @description Item subtotal of delivered orders.
             */
            gmv_santim: number;
            /** Delivery Fee Santim */
            delivery_fee_santim: number;
            /** Service Fee Santim */
            service_fee_santim: number;
            /** Discount Santim */
            discount_santim: number;
            /**
             * Total Santim
             * @description What customers paid for delivered orders.
             */
            total_santim: number;
            /** Commission Santim */
            commission_santim: number;
            /** Courier Earning Santim */
            courier_earning_santim: number;
        };
        /** SearchOut */
        SearchOut: {
            /**
             * Merchants
             * @description Best match first, at most 20.
             */
            merchants: components["schemas"]["MerchantCardOut"][];
            /**
             * Products
             * @description Best match first, at most 20.
             */
            products: components["schemas"]["ProductHitOut"][];
        };
        /** SectionCreateIn */
        SectionCreateIn: {
            /**
             * Name
             * @example Breakfast
             */
            name: string;
            /**
             * Sort Order
             * @description Lower comes first.
             * @default 0
             */
            sort_order: number;
        };
        /** SectionListOut */
        SectionListOut: {
            /**
             * Items
             * @description By sort_order, then creation.
             */
            items: components["schemas"]["SectionOut"][];
        };
        /** SectionOut */
        SectionOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Sort Order */
            sort_order: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** SectionUpdateIn */
        SectionUpdateIn: {
            /** Name */
            name?: string | null;
            /** Sort Order */
            sort_order?: number | null;
        };
        /**
         * SettlementChoice
         * @description Where the money of an order cancelled or failed with less than a full refund goes.
         *
         *     ``retain_platform``: the platform keeps what was not refunded.
         *     ``compensate_merchant``: the merchant earns subtotal minus commission, the
         *     courier its fee if the order was picked up, the platform the rest (it
         *     funds any shortfall).
         * @enum {string}
         */
        SettlementChoice: "retain_platform" | "compensate_merchant";
        /** SettlementIn */
        SettlementIn: {
            /** @description retain_platform: the platform keeps what was not refunded. compensate_merchant: the merchant earns subtotal minus commission, the courier its fee if the order was picked up. */
            choice: components["schemas"]["SettlementChoice"];
            /**
             * Reason
             * @description Why; stored on the order and in the audit log.
             */
            reason: string;
        };
        /** SettlementReportOut */
        SettlementReportOut: {
            /**
             * From Date
             * Format: date
             */
            from_date: string;
            /**
             * To Date
             * Format: date
             */
            to_date: string;
            party_type: components["schemas"]["PayoutPartyType"];
            /**
             * Rows
             * @description Largest closing balance first.
             */
            rows: components["schemas"]["SettlementRowOut"][];
        };
        /** SettlementRowOut */
        SettlementRowOut: {
            party_type: components["schemas"]["PayoutPartyType"];
            /**
             * Party Id
             * Format: uuid
             */
            party_id: string;
            /** Name */
            name: string;
            /**
             * Opening Balance Santim
             * @description Owed before from_date.
             */
            opening_balance_santim: number;
            /**
             * Earned Santim
             * @description Order payments, commission and courier fees.
             */
            earned_santim: number;
            /**
             * Refunds Santim
             * @description Reversed by refunds (negative).
             */
            refunds_santim: number;
            /** Adjustments Santim */
            adjustments_santim: number;
            /**
             * Payouts Santim
             * @description Paid out (negative).
             */
            payouts_santim: number;
            /**
             * Closing Balance Santim
             * @description Owed at the end of to_date.
             */
            closing_balance_santim: number;
        };
        /** StaffInviteIn */
        StaffInviteIn: {
            /**
             * Phone
             * @description Ethiopian mobile number. They sign in with it in the merchant app or portal.
             * @example 0911223344
             */
            phone: string;
        };
        /** StaffListOut */
        StaffListOut: {
            /**
             * Items
             * @description The owner first, then staff by when they joined.
             */
            items: components["schemas"]["StaffOut"][];
        };
        /** StaffOut */
        StaffOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * User Id
             * Format: uuid
             */
            user_id: string;
            role: components["schemas"]["MerchantStaffRole"];
            /** Phone */
            phone: string | null;
            /** Full Name */
            full_name: string | null;
            /**
             * Has Signed In
             * @description False until they first sign in.
             */
            has_signed_in: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** StatusChangeOut */
        StatusChangeOut: {
            /** @description Null for the order's creation. */
            from_status: components["schemas"]["OrderStatus"] | null;
            to_status: components["schemas"]["OrderStatus"];
            actor_role: components["schemas"]["ActorRole"];
            /** Reason */
            reason: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** StatusCount */
        StatusCount: {
            status: components["schemas"]["OrderStatus"];
            /** Count */
            count: number;
        };
        /** StoreStatusOut */
        StoreStatusOut: {
            /**
             * Merchant Id
             * Format: uuid
             */
            merchant_id: string;
            /**
             * Is Open
             * @description The manual switch. Customers can order only while it is on, the merchant is approved and its opening hours say open.
             */
            is_open: boolean;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** TokenPairOut */
        TokenPairOut: {
            /**
             * Token Type
             * @default bearer
             * @constant
             */
            token_type: "bearer";
            /** Access Token */
            access_token: string;
            /**
             * Access Token Expires In
             * @description Seconds.
             */
            access_token_expires_in: number;
            /** Refresh Token */
            refresh_token: string;
            /**
             * Refresh Token Expires In
             * @description Seconds.
             */
            refresh_token_expires_in: number;
            user: components["schemas"]["AuthUserOut"];
        };
        /** UploadOut */
        UploadOut: {
            /** Object Key */
            object_key: string;
            purpose: components["schemas"]["UploadPurpose"];
            /** Content Type */
            content_type: string;
            /** Size */
            size: number;
            status: components["schemas"]["UploadStatus"];
            /**
             * Public Url
             * @description Permanent URL for product images and logos; null for private documents.
             */
            public_url: string | null;
        };
        /**
         * UploadPurpose
         * @enum {string}
         */
        UploadPurpose: "merchant_doc" | "courier_doc" | "product_image" | "merchant_logo" | "delivery_issue_photo" | "parcel_photo" | "parcel_courier_photo";
        /**
         * UploadStatus
         * @enum {string}
         */
        UploadStatus: "pending" | "confirmed";
        /**
         * UserRole
         * @enum {string}
         */
        UserRole: "customer" | "merchant_owner" | "merchant_staff" | "courier" | "admin";
        /**
         * UserStatus
         * @enum {string}
         */
        UserStatus: "active" | "suspended" | "deleted";
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /**
         * VehicleType
         * @enum {string}
         */
        VehicleType: "bicycle" | "motorbike" | "car" | "bajaj";
        /**
         * WaitStop
         * @description Where the courier waited: the pickup point, the drop-off, or back at the sender.
         * @enum {string}
         */
        WaitStop: "pickup" | "dropoff" | "return";
        /** WebhookAckOut */
        WebhookAckOut: {
            /**
             * Received
             * @default true
             */
            received: boolean;
        };
        /** WithdrawIn */
        WithdrawIn: {
            /**
             * Amount Santim
             * @example 50000
             */
            amount_santim: number;
        };
        /**
         * WithdrawalBlock
         * @description Why nothing can be withdrawn now, whatever the amount.
         * @enum {string}
         */
        WithdrawalBlock: "not_active" | "no_account" | "account_unverified" | "account_changed" | "daily_limit" | "below_minimum";
        /**
         * WithdrawalSettingsValues
         * @description Payouts to couriers and merchants; the ``PUT /admin/settings/withdrawals`` body.
         */
        WithdrawalSettingsValues: {
            /**
             * Min Withdrawal Santim
             * @description Smallest withdrawal, and smallest balance the weekly payout pays.
             */
            min_withdrawal_santim: number;
            /**
             * Max Withdrawals Per Day
             * @description Per courier or merchant and local day.
             */
            max_withdrawals_per_day: number;
            /**
             * Withdrawal Fee Santim
             * @description Taken out of each on-demand withdrawal; below min_withdrawal_santim. The weekly payout is free.
             */
            withdrawal_fee_santim: number;
        };
        /** WsTicketOut */
        WsTicketOut: {
            /**
             * Ticket
             * @description Open /ws?ticket=<ticket> with it; it works once.
             */
            ticket: string;
            /**
             * Expires In
             * @description Seconds the ticket stays valid.
             * @example 30
             */
            expires_in: number;
        };
        /** ZoneCheckOut */
        ZoneCheckOut: {
            /**
             * Inside
             * @description True when the point is inside an active delivery zone.
             */
            inside: boolean;
        };
        /** ZoneCreateIn */
        ZoneCreateIn: {
            /** Name */
            name: string;
            polygon: components["schemas"]["GeoJsonPolygon"];
            /**
             * Is Active
             * @default true
             */
            is_active: boolean;
        };
        /** ZoneOut */
        ZoneOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            polygon: components["schemas"]["GeoJsonPolygonOut"];
            /** Is Active */
            is_active: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * ZoneUpdateIn
         * @description Only the fields sent change.
         */
        ZoneUpdateIn: {
            /** Name */
            name?: string | null;
            polygon?: components["schemas"]["GeoJsonPolygon"] | null;
            /** Is Active */
            is_active?: boolean | null;
        };
        /**
         * MerchantSort
         * @enum {string}
         */
        app__modules__browse__schemas__MerchantSort: "distance" | "rating";
        /** AdminDocumentOut */
        app__modules__couriers__schemas__AdminDocumentOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            type: components["schemas"]["CourierDocumentType"];
            status: components["schemas"]["CourierDocumentStatus"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Url
             * @description Presigned download URL, valid for url_expires_in seconds.
             */
            url: string;
            /** Url Expires In */
            url_expires_in: number;
            /**
             * Content Type
             * @description image/jpeg, image/png, image/webp or application/pdf.
             * @example application/pdf
             */
            content_type: string;
        };
        /** DocumentIn */
        app__modules__couriers__schemas__DocumentIn: {
            type: components["schemas"]["CourierDocumentType"];
            /**
             * Object Key
             * @description object_key of a confirmed courier_doc upload.
             */
            object_key: string;
        };
        /** DocumentOut */
        app__modules__couriers__schemas__DocumentOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            type: components["schemas"]["CourierDocumentType"];
            status: components["schemas"]["CourierDocumentStatus"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** RejectIn */
        app__modules__couriers__schemas__RejectIn: {
            /**
             * Reason
             * @description Shown to the courier.
             */
            reason: string;
        };
        /**
         * MerchantSort
         * @enum {string}
         */
        app__modules__merchants__repository__MerchantSort: "updated_at" | "-updated_at" | "created_at" | "-created_at" | "name" | "-name";
        /** AdminDocumentOut */
        app__modules__merchants__schemas__AdminDocumentOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            type: components["schemas"]["MerchantDocumentType"];
            status: components["schemas"]["MerchantDocumentStatus"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Url
             * @description Presigned download URL, valid for url_expires_in seconds.
             */
            url: string;
            /** Url Expires In */
            url_expires_in: number;
            /**
             * Content Type
             * @description image/jpeg, image/png, image/webp or application/pdf.
             * @example application/pdf
             */
            content_type: string;
        };
        /** DocumentIn */
        app__modules__merchants__schemas__DocumentIn: {
            type: components["schemas"]["MerchantDocumentType"];
            /**
             * Object Key
             * @description object_key of a confirmed merchant_doc upload.
             */
            object_key: string;
        };
        /** DocumentOut */
        app__modules__merchants__schemas__DocumentOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            type: components["schemas"]["MerchantDocumentType"];
            status: components["schemas"]["MerchantDocumentStatus"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** RejectIn */
        app__modules__merchants__schemas__RejectIn: {
            /**
             * Reason
             * @description Shown to the merchant owner.
             */
            reason: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    health_api_v1_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthResponse"];
                };
            };
        };
    };
    ready_api_v1_ready_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReadinessResponse"];
                };
            };
            /** @description A dependency is unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    request_otp_api_v1_auth_otp_request_post: {
        parameters: {
            query?: never;
            header?: {
                "accept-language"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OtpRequestIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OtpRequestOut"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    verify_otp_api_v1_auth_otp_verify_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OtpVerifyIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OtpVerifyOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    google_login_api_v1_auth_google_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GoogleLoginIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GoogleLoginOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    refresh_api_v1_auth_refresh_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RefreshIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TokenPairOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    logout_api_v1_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LogoutIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    admin_login_api_v1_auth_admin_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminLoginIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TokenPairOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    request_phone_otp_api_v1_me_phone_otp_request_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PhoneOtpRequestIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OtpRequestOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    verify_phone_otp_api_v1_me_phone_otp_verify_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PhoneOtpVerifyIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthUserOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    link_google_api_v1_me_identities_google_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LinkGoogleIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IdentityOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    unlink_google_api_v1_me_identities_google_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_profile_api_v1_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProfileOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_profile_api_v1_me_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProfileUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProfileOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_addresses_api_v1_me_addresses_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AddressListOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_address_api_v1_me_addresses_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AddressCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AddressOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_address_api_v1_me_addresses__address_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                address_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AddressOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_address_api_v1_me_addresses__address_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                address_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_address_api_v1_me_addresses__address_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                address_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AddressUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AddressOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    register_device_api_v1_devices_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeviceRegisterIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeviceOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    unregister_device_api_v1_devices_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeviceUnregisterIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_notifications_api_v1_notifications_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_NotificationOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    issue_ticket_api_v1_realtime_ticket_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WsTicketOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    presign_upload_api_v1_uploads_presign_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PresignIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PresignOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    confirm_upload_api_v1_uploads_confirm_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConfirmIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UploadOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    relay_upload_api_v1_uploads_relay__token__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RelayOut"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_my_merchant_api_v1_merchants_me_get: {
        parameters: {
            query?: {
                /** @description Which merchant; may be omitted by someone who works for only one. */
                merchant_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantOwnerMeOut"] | components["schemas"]["MerchantStaffMeOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_merchants_api_v1_merchants_get: {
        parameters: {
            query: {
                lat: number;
                lng: number;
                category?: components["schemas"]["MerchantCategory"] | null;
                q?: string | null;
                open_now?: boolean;
                sort?: components["schemas"]["app__modules__browse__schemas__MerchantSort"];
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_MerchantCardOut_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_merchant_api_v1_merchants_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MerchantCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_merchant_api_v1_merchants__merchant_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MerchantUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    add_document_api_v1_merchants__merchant_id__documents_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["app__modules__merchants__schemas__DocumentIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["app__modules__merchants__schemas__DocumentOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    submit_merchant_api_v1_merchants__merchant_id__submit_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_staff_api_v1_merchants__merchant_id__staff_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StaffListOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    invite_staff_api_v1_merchants__merchant_id__staff_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StaffInviteIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StaffOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    remove_staff_api_v1_merchants__merchant_id__staff__staff_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                staff_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_merchants_api_v1_admin_merchants_get: {
        parameters: {
            query?: {
                status?: components["schemas"]["MerchantStatus"] | null;
                category?: components["schemas"]["MerchantCategory"] | null;
                /** @description Part of the name or phone. */
                q?: string | null;
                sort?: components["schemas"]["app__modules__merchants__repository__MerchantSort"];
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_MerchantSummaryOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_merchant_api_v1_admin_merchants__merchant_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    approve_merchant_api_v1_admin_merchants__merchant_id__approve_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reject_merchant_api_v1_admin_merchants__merchant_id__reject_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["app__modules__merchants__schemas__RejectIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    suspend_merchant_api_v1_admin_merchants__merchant_id__suspend_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reactivate_merchant_api_v1_admin_merchants__merchant_id__reactivate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    set_merchant_commission_api_v1_admin_merchants__merchant_id__commission_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CommissionIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    admin_list_merchant_categories_api_v1_admin_merchant_categories_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantCategoryStateOut"][];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    admin_set_merchant_category_api_v1_admin_merchant_categories__category__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                category: components["schemas"]["MerchantCategory"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MerchantCategoryStateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantCategoryStateOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_active_merchant_categories_api_v1_merchant_categories_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantCategoriesOut"];
                };
            };
        };
    };
    open_store_api_v1_merchant_store_open_post: {
        parameters: {
            query?: {
                /** @description Which merchant; may be omitted by someone who works for only one. */
                merchant_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StoreStatusOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    close_store_api_v1_merchant_store_close_post: {
        parameters: {
            query?: {
                /** @description Which merchant; may be omitted by someone who works for only one. */
                merchant_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StoreStatusOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_my_courier_api_v1_couriers_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_my_courier_api_v1_couriers_me_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CourierCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_my_courier_api_v1_couriers_me_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CourierUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    add_my_document_api_v1_couriers_me_documents_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["app__modules__couriers__schemas__DocumentIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["app__modules__couriers__schemas__DocumentOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    submit_my_courier_api_v1_couriers_me_submit_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_couriers_api_v1_admin_couriers_get: {
        parameters: {
            query?: {
                status?: components["schemas"]["CourierStatus"] | null;
                vehicle_type?: components["schemas"]["VehicleType"] | null;
                is_online?: boolean | null;
                /** @description Part of the name, plate or phone. */
                q?: string | null;
                sort?: components["schemas"]["CourierSort"];
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_CourierSummaryOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_courier_api_v1_admin_couriers__courier_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                courier_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    approve_courier_api_v1_admin_couriers__courier_id__approve_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                courier_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reject_courier_api_v1_admin_couriers__courier_id__reject_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                courier_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["app__modules__couriers__schemas__RejectIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    suspend_courier_api_v1_admin_couriers__courier_id__suspend_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                courier_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reactivate_courier_api_v1_admin_couriers__courier_id__reactivate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                courier_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_sections_api_v1_merchants__merchant_id__sections_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SectionListOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_section_api_v1_merchants__merchant_id__sections_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SectionCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SectionOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_section_api_v1_merchants__merchant_id__sections__section_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                section_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_section_api_v1_merchants__merchant_id__sections__section_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                section_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SectionUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SectionOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_products_api_v1_merchants__merchant_id__catalog_products_get: {
        parameters: {
            query?: {
                section_id?: string | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_ProductOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_product_api_v1_merchants__merchant_id__products_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProductCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProductOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    bulk_set_availability_api_v1_merchants__merchant_id__products_availability_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BulkAvailabilityIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BulkAvailabilityOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    import_products_api_v1_merchants__merchant_id__products_import_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProductImportIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProductImportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_product_api_v1_merchants__merchant_id__products__product_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                product_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProductOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_product_api_v1_merchants__merchant_id__products__product_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                product_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_product_api_v1_merchants__merchant_id__products__product_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                product_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProductUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProductOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    set_availability_api_v1_merchants__merchant_id__products__product_id__availability_patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                product_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AvailabilityIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProductOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_option_group_api_v1_merchants__merchant_id__products__product_id__option_groups_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                product_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OptionGroupCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OptionGroupOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_option_group_api_v1_merchants__merchant_id__option_groups__group_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                group_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_option_group_api_v1_merchants__merchant_id__option_groups__group_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                group_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OptionGroupUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OptionGroupOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_option_api_v1_merchants__merchant_id__option_groups__group_id__options_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                group_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OptionCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OptionOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_option_api_v1_merchants__merchant_id__options__option_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                option_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_option_api_v1_merchants__merchant_id__options__option_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
                option_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OptionUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OptionOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    admin_list_categories_api_v1_admin_categories_get: {
        parameters: {
            query?: {
                merchant_category?: components["schemas"]["MerchantCategory"] | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_CategoryAdminOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    admin_create_category_api_v1_admin_categories_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CategoryCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CategoryAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    admin_reorder_categories_api_v1_admin_categories_reorder_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CategoryReorderIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CategoryAdminOut"][];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    admin_get_category_api_v1_admin_categories__category_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                category_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CategoryAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    admin_delete_category_api_v1_admin_categories__category_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                category_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    admin_update_category_api_v1_admin_categories__category_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                category_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CategoryUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CategoryAdminOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_categories_api_v1_categories_get: {
        parameters: {
            query?: {
                merchant_category?: components["schemas"]["MerchantCategory"] | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CategoryTreeListOut"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_merchant_api_v1_merchants__id_or_slug__get: {
        parameters: {
            query?: {
                lat?: number | null;
                lng?: number | null;
            };
            header?: never;
            path: {
                id_or_slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantDetailOut"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_merchant_products_api_v1_merchants__id_or_slug__products_get: {
        parameters: {
            query?: {
                /** @description Only this section; omit for the whole menu. */
                section_id?: string | null;
                /** @description next_cursor of the previous page. */
                cursor?: string | null;
                limit?: number;
            };
            header?: never;
            path: {
                id_or_slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProductPageOut"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_product_api_v1_products__product_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                product_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProductDetailOut"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    search_api_v1_search_get: {
        parameters: {
            query: {
                q: string;
                lat: number;
                lng: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SearchOut"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_settings_api_v1_admin_settings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlatformSettingsOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_settings_api_v1_admin_settings_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlatformSettingsValues"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlatformSettingsOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_parcel_settings_api_v1_admin_settings_parcels_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ParcelSettingsValues-Input"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlatformSettingsOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_withdrawal_settings_api_v1_admin_settings_withdrawals_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WithdrawalSettingsValues"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlatformSettingsOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_zones_api_v1_admin_zones_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_ZoneOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_zone_api_v1_admin_zones_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ZoneCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ZoneOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_zone_api_v1_admin_zones__zone_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                zone_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ZoneOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_zone_api_v1_admin_zones__zone_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                zone_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_zone_api_v1_admin_zones__zone_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                zone_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ZoneUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ZoneOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    check_zone_api_v1_zones_check_get: {
        parameters: {
            query: {
                lat: number;
                lng: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ZoneCheckOut"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    search_places_api_v1_geo_search_get: {
        parameters: {
            query: {
                q: string;
                lat: number;
                lng: number;
            };
            header?: {
                "accept-language"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlaceSearchOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reverse_geocode_api_v1_geo_reverse_get: {
        parameters: {
            query: {
                lat: number;
                lng: number;
            };
            header?: {
                "accept-language"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReverseOut"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_landmarks_api_v1_admin_landmarks_get: {
        parameters: {
            query?: {
                q?: string | null;
                category?: components["schemas"]["LandmarkCategory"] | null;
                is_active?: boolean | null;
                needs_verification?: boolean | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_LandmarkOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_landmark_api_v1_admin_landmarks_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LandmarkCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LandmarkOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_landmark_api_v1_admin_landmarks__landmark_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                landmark_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LandmarkOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_landmark_api_v1_admin_landmarks__landmark_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                landmark_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LandmarkUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LandmarkOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_cart_api_v1_cart_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CartOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    clear_cart_api_v1_cart_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    add_item_api_v1_cart_items_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Clients must send it: unique per logical request; reuse it only to retry the same request. Optional only for older clients. */
                "Idempotency-Key"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CartItemAddIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CartOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_item_api_v1_cart_items__item_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_item_api_v1_cart_items__item_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CartItemUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CartOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    quote_api_v1_checkout_quote_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["QuoteIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuoteOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    place_api_v1_checkout_place_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlaceIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlaceOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_orders_api_v1_orders_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_OrderSummaryOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_order_api_v1_orders__order_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OrderDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    cancel_order_api_v1_orders__order_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CancelIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OrderDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_merchant_orders_api_v1_merchant_orders_get: {
        parameters: {
            query?: {
                /** @description Which merchant; may be omitted by someone who works for only one. */
                merchant_id?: string | null;
                status?: components["schemas"]["OrderStatus"] | null;
                /** @description Orders placed on this day in Africa/Addis_Ababa. */
                date?: string | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_MerchantOrderSummaryOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_merchant_order_api_v1_merchant_orders__order_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantOrderDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    accept_order_api_v1_merchant_orders__order_id__accept_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MerchantAcceptIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantOrderDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reject_order_api_v1_merchant_orders__order_id__reject_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MerchantRejectIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantOrderDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    mark_preparing_api_v1_merchant_orders__order_id__preparing_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantOrderDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    mark_ready_api_v1_merchant_orders__order_id__ready_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantOrderDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    initiate_api_v1_payments_initiate_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PaymentInitiateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PaymentInitiateOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    payment_status_api_v1_payments__payment_id__status_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                payment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PaymentStatusOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    chapa_webhook_api_v1_payments_webhooks_chapa_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WebhookAckOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_refunds_api_v1_admin_refunds_get: {
        parameters: {
            query?: {
                status?: components["schemas"]["RefundStatus"] | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_RefundOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    mark_refunded_api_v1_admin_refunds__refund_id__mark_refunded_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path: {
                refund_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RefundMarkProcessedIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RefundOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_payments_api_v1_admin_payments_get: {
        parameters: {
            query?: {
                status?: components["schemas"]["PaymentStatus"] | null;
                provider?: components["schemas"]["PaymentProviderName"] | null;
                /** @description Exact tx_ref, provider reference or order code. */
                q?: string | null;
                /** @description Created on or after this day (Africa/Addis_Ababa). */
                from_date?: string | null;
                /** @description Created on or before this day (Africa/Addis_Ababa). */
                to_date?: string | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_AdminPaymentOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_codes_api_v1_admin_promo_codes_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_PromoCodeOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_code_api_v1_admin_promo_codes_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PromoCodeCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PromoCodeOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_code_api_v1_admin_promo_codes__promo_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                promo_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PromoCodeOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_code_api_v1_admin_promo_codes__promo_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                promo_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_code_api_v1_admin_promo_codes__promo_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                promo_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PromoCodeUpdateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PromoCodeOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    go_online_api_v1_courier_online_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierShiftOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    go_offline_api_v1_courier_offline_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierShiftOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_location_api_v1_courier_location_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LocationIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LocationOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    current_offer_api_v1_courier_offers_current_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurrentOfferOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    accept_offer_api_v1_courier_offers__offer_id__accept_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeliveryOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    decline_offer_api_v1_courier_offers__offer_id__decline_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeclineIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OfferOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    arrived_at_merchant_api_v1_courier_orders__order_id__arrived_at_merchant_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeliveryOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    picked_up_api_v1_courier_orders__order_id__picked_up_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeliveryOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    arrived_at_customer_api_v1_courier_orders__order_id__arrived_at_customer_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeliveryOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    deliver_api_v1_courier_orders__order_id__deliver_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeliverIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeliveryOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    report_issue_api_v1_courier_orders__order_id__issue_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["IssueIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IssueOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delivery_history_api_v1_courier_deliveries_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_DeliveryHistoryOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    current_delivery_api_v1_courier_deliveries_current_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurrentDeliveryOut"];
                };
            };
            /** @description The courier has no active delivery. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_orders_as_admin_api_v1_admin_orders_get: {
        parameters: {
            query?: {
                /** @description true: the attention queue, oldest flag first; false: the rest. */
                needs_attention?: boolean | null;
                /** @description Only this customer's orders. */
                customer_id?: string | null;
                status?: components["schemas"]["OrderStatus"] | null;
                /** @description Only this merchant's orders. */
                merchant_id?: string | null;
                /** @description Only orders assigned to this courier. */
                courier_id?: string | null;
                /** @description Placed on or after this day (Africa/Addis_Ababa). */
                from_date?: string | null;
                /** @description Placed on or before this day (Africa/Addis_Ababa). */
                to_date?: string | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_AdminOrderSummaryOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_order_as_admin_api_v1_admin_orders__order_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminOrderDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    unlock_delivery_otp_api_v1_admin_orders__order_id__unlock_otp_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminUnlockOtpIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminOrderOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    fail_order_api_v1_admin_orders__order_id__fail_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminFailIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminOrderOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    cancel_order_as_admin_api_v1_admin_orders__order_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminCancelIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminOrderOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reassign_api_v1_admin_orders__order_id__reassign_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReassignIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminOrderOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    couriers_near_order_api_v1_admin_orders__order_id__couriers_get: {
        parameters: {
            query?: {
                /** @description Search radius around the merchant. */
                radius_m?: number;
            };
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NearbyCourierOut"][];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    live_map_api_v1_admin_live_map_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LiveMapOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_review_api_v1_orders__order_id__reviews_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_my_complaints_api_v1_complaints_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_ComplaintOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_complaint_api_v1_complaints_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComplaintCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComplaintDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_my_complaint_api_v1_complaints__complaint_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                complaint_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComplaintDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_complaints_api_v1_admin_complaints_get: {
        parameters: {
            query?: {
                status?: components["schemas"]["ComplaintStatus"] | null;
                assigned_admin_id?: string | null;
                category?: components["schemas"]["ComplaintCategory"] | null;
                order_id?: string | null;
                /** @description Only complaints nobody has taken. */
                unassigned?: boolean;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_ComplaintOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_complaint_api_v1_admin_complaints__complaint_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                complaint_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComplaintDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    assign_complaint_api_v1_admin_complaints__complaint_id__assign_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                complaint_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComplaintAssignIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComplaintDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    change_complaint_status_api_v1_admin_complaints__complaint_id__status_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                complaint_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComplaintStatusIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComplaintDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    add_complaint_note_api_v1_admin_complaints__complaint_id__notes_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                complaint_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComplaintNoteIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComplaintDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    link_complaint_order_api_v1_admin_complaints__complaint_id__order_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                complaint_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComplaintLinkOrderIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComplaintDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    merchant_earnings_api_v1_merchant_earnings_get: {
        parameters: {
            query: {
                /** @description First local day, YYYY-MM-DD. */
                from: string;
                /** @description Last local day (inclusive). */
                to: string;
                /** @description Which merchant; may be omitted by someone who works for only one. */
                merchant_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantEarningsOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    courier_earnings_api_v1_courier_earnings_get: {
        parameters: {
            query: {
                /** @description First local day, YYYY-MM-DD. */
                from: string;
                /** @description Last local day (inclusive). */
                to: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierEarningsOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    customer_balances_api_v1_admin_ledger_customer_balances_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_CustomerBalanceOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_payouts_api_v1_admin_payouts_get: {
        parameters: {
            query?: {
                status?: components["schemas"]["PayoutStatus"] | null;
                kind?: components["schemas"]["PayoutKind"] | null;
                /** @description One weekly run. */
                batch_id?: string | null;
                party_type?: components["schemas"]["PayoutPartyType"] | null;
                party_id?: string | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_PayoutOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_payout_api_v1_admin_payouts_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PayoutCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    party_balances_api_v1_admin_payouts_balances_get: {
        parameters: {
            query: {
                party_type: components["schemas"]["PayoutPartyType"];
                /** @description Part of the name. */
                q?: string | null;
                /** @description Only parties with a balance or a requested payout. */
                nonzero_only?: boolean;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_PartyBalanceOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_batches_api_v1_admin_payouts_batches_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_PayoutBatchOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_account_changes_api_v1_admin_payouts_account_changes_get: {
        parameters: {
            query?: {
                party_type?: components["schemas"]["PayoutPartyType"] | null;
                party_id?: string | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_PayoutAccountChangeOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    funds_check_api_v1_admin_payouts_funds_check_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FundsCheckOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    report_funds_api_v1_admin_payouts_funds_check_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FundsReportIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FundsCheckOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    approve_account_name_api_v1_admin_payouts_accounts__party_type___party_id__approve_name_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                party_type: components["schemas"]["PayoutPartyType"];
                party_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NameApprovalIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutAccountOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_payout_api_v1_admin_payouts__payout_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                payout_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    start_payout_api_v1_admin_payouts__payout_id__start_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                payout_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    fail_payout_api_v1_admin_payouts__payout_id__fail_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                payout_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PayoutFailIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    mark_paid_api_v1_admin_payouts__payout_id__mark_paid_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path: {
                payout_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PayoutMarkPaidIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    cancel_payout_api_v1_admin_payouts__payout_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                payout_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    courier_payouts_api_v1_courier_payouts_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_CourierPayoutOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    courier_payout_summary_api_v1_courier_payouts_summary_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutSummaryOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_courier_payout_settings_api_v1_courier_payouts_settings_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PayoutPreferencesIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutSummaryOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    courier_withdraw_api_v1_courier_payouts_withdraw_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WithdrawIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierPayoutOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_admin_me_api_v1_admin_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminMeOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_roles_api_v1_admin_roles_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminRoleOut"][];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_admins_api_v1_admin_admins_get: {
        parameters: {
            query?: {
                /** @description Part of the name or email. */
                q?: string | null;
                status?: components["schemas"]["UserStatus"] | null;
                role_id?: string | null;
                sort?: components["schemas"]["AdminSort"];
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_AdminUserOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_admin_api_v1_admin_admins_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUserOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_admin_api_v1_admin_admins__admin_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                admin_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUserOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    assign_role_api_v1_admin_admins__admin_id__role_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                admin_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminRoleAssignIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUserOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    deactivate_admin_api_v1_admin_admins__admin_id__deactivate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                admin_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUserOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reactivate_admin_api_v1_admin_admins__admin_id__reactivate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                admin_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUserOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_overview_api_v1_admin_stats_overview_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OverviewOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_customers_api_v1_admin_customers_get: {
        parameters: {
            query?: {
                /** @description Part of the name or email, or phone digits (0911…, 911…, +251911…). */
                q?: string | null;
                status?: components["schemas"]["UserStatus"] | null;
                sort?: components["schemas"]["CustomerSort"];
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_CustomerSummaryOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_customer_api_v1_admin_customers__customer_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                customer_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CustomerDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    suspend_customer_api_v1_admin_customers__customer_id__suspend_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                customer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CustomerSuspendIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CustomerDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reactivate_customer_api_v1_admin_customers__customer_id__reactivate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                customer_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CustomerDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_audit_logs_api_v1_admin_audit_logs_get: {
        parameters: {
            query?: {
                actor_user_id?: string | null;
                /** @description Part of the admin's email or name. */
                actor?: string | null;
                entity_type?: string | null;
                entity_id?: string | null;
                action?: string | null;
                /** @description First local day, YYYY-MM-DD. */
                from?: string | null;
                /** @description Last local day (inclusive). */
                to?: string | null;
                sort?: components["schemas"]["AuditSort"];
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_AuditLogOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_entity_types_api_v1_admin_audit_logs_entity_types_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": string[];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    sales_api_v1_admin_reports_sales_get: {
        parameters: {
            query: {
                /** @description First local day (Africa/Addis_Ababa), inclusive. */
                from_date: string;
                /** @description Last local day, inclusive; at most 366 days after from_date. */
                to_date: string;
                granularity?: components["schemas"]["Granularity"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SalesReportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    parcels_api_v1_admin_reports_parcels_get: {
        parameters: {
            query: {
                /** @description First local day (Africa/Addis_Ababa), inclusive. */
                from_date: string;
                /** @description Last local day, inclusive; at most 366 days after from_date. */
                to_date: string;
                granularity?: components["schemas"]["Granularity"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ParcelsReportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    merchants_api_v1_admin_reports_merchants_get: {
        parameters: {
            query: {
                /** @description First local day (Africa/Addis_Ababa), inclusive. */
                from_date: string;
                /** @description Last local day, inclusive; at most 366 days after from_date. */
                to_date: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantsReportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    couriers_api_v1_admin_reports_couriers_get: {
        parameters: {
            query: {
                /** @description First local day (Africa/Addis_Ababa), inclusive. */
                from_date: string;
                /** @description Last local day, inclusive; at most 366 days after from_date. */
                to_date: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CouriersReportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    cancellations_api_v1_admin_reports_cancellations_get: {
        parameters: {
            query: {
                /** @description First local day (Africa/Addis_Ababa), inclusive. */
                from_date: string;
                /** @description Last local day, inclusive; at most 366 days after from_date. */
                to_date: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CancellationsReportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    commission_api_v1_admin_reports_commission_get: {
        parameters: {
            query: {
                /** @description First local day (Africa/Addis_Ababa), inclusive. */
                from_date: string;
                /** @description Last local day, inclusive; at most 366 days after from_date. */
                to_date: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CommissionReportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    settlement_api_v1_admin_reports_settlement_get: {
        parameters: {
            query: {
                /** @description First local day (Africa/Addis_Ababa), inclusive. */
                from_date: string;
                /** @description Last local day, inclusive; at most 366 days after from_date. */
                to_date: string;
                party_type: components["schemas"]["PayoutPartyType"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SettlementReportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_exports_api_v1_admin_reports_exports_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_ExportOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_export_api_v1_admin_reports_exports_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExportCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExportOut"];
                };
            };
            /** @description Accepted */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_export_api_v1_admin_reports_exports__export_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                export_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExportOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    merchant_payouts_api_v1_merchant_payouts_get: {
        parameters: {
            query?: {
                /** @description Which merchant; may be omitted by someone who works for only one. */
                merchant_id?: string | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_MerchantPayoutOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    merchant_payout_summary_api_v1_merchant_payouts_summary_get: {
        parameters: {
            query?: {
                /** @description Which merchant; may be omitted by someone who works for only one. */
                merchant_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutSummaryOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_merchant_payout_settings_api_v1_merchant_payouts_settings_patch: {
        parameters: {
            query?: {
                /** @description Which merchant; may be omitted by someone who works for only one. */
                merchant_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PayoutPreferencesIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutSummaryOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    merchant_withdraw_api_v1_merchant_payouts_withdraw_post: {
        parameters: {
            query?: {
                /** @description Which merchant; may be omitted by someone who works for only one. */
                merchant_id?: string | null;
            };
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WithdrawIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MerchantPayoutOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    payout_options_api_v1_payout_options_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutOptionsOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_courier_payout_account_api_v1_couriers_me_payout_account_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutAccountOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    put_courier_payout_account_api_v1_couriers_me_payout_account_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PayoutAccountChangeIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutAccountOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    request_courier_payout_account_otp_api_v1_couriers_me_payout_account_otp_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OtpRequestOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_merchant_payout_account_api_v1_merchants__merchant_id__payout_account_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutAccountOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    put_merchant_payout_account_api_v1_merchants__merchant_id__payout_account_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PayoutAccountChangeIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PayoutAccountOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    request_merchant_payout_account_otp_api_v1_merchants__merchant_id__payout_account_otp_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                merchant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OtpRequestOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_courier_bonuses_api_v1_admin_couriers__courier_id__bonuses_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path: {
                courier_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_AdminCourierBonusOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    grant_courier_bonus_api_v1_admin_couriers__courier_id__bonuses_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path: {
                courier_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CourierBonusIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminCourierBonusOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_my_bonuses_api_v1_courier_bonuses_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_CourierBonusOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    parcel_config_api_v1_parcels_config_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ParcelConfigOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    quote_api_v1_parcels_quote_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ParcelQuoteIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ParcelQuoteOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_parcels_api_v1_parcels_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_ParcelSummaryOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_parcel_api_v1_parcels_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ParcelCreateIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Bad Gateway */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_parcel_api_v1_parcels__parcel_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    cancel_parcel_api_v1_parcels__parcel_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ParcelCancelIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_parcels_as_admin_api_v1_admin_parcels_get: {
        parameters: {
            query?: {
                status?: components["schemas"]["ParcelStatus"] | null;
                size?: components["schemas"]["ParcelSize"] | null;
                /** @description Only this sender's parcels. */
                sender_user_id?: string | null;
                /** @description Exact, case-insensitive. */
                short_code?: string | null;
                /** @description Created on or after this day (Africa/Addis_Ababa). */
                from_date?: string | null;
                /** @description Created on or before this day (Africa/Addis_Ababa). */
                to_date?: string | null;
                /** @description Only this courier's. */
                courier_id?: string | null;
                /** @description Only the attention queue: flagged parcels and those still without a courier after 15 minutes, oldest first. */
                needs_attention?: boolean;
                /** @description Only this kind of attention (implies the queue). */
                attention?: components["schemas"]["ParcelAttention"] | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_AdminParcelSummaryOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_parcel_as_admin_api_v1_admin_parcels__parcel_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    return_parcel_api_v1_admin_parcels__parcel_id__return_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminParcelReasonIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    fail_parcel_api_v1_admin_parcels__parcel_id__fail_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminParcelFailIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    refund_parcel_api_v1_admin_parcels__parcel_id__refund_post: {
        parameters: {
            query?: never;
            header: {
                /** @description Unique per logical request; reuse it only to retry the same request. */
                "Idempotency-Key": string;
            };
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminParcelRefundIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    resolve_parcel_api_v1_admin_parcels__parcel_id__resolve_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminParcelReasonIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    unlock_parcel_code_api_v1_admin_parcels__parcel_id__unlock_otp_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminUnlockOtpIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reassign_parcel_api_v1_admin_parcels__parcel_id__reassign_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AdminParcelReassignIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminParcelDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    current_parcel_offer_api_v1_courier_parcel_offers_current_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurrentParcelOfferOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    accept_parcel_offer_api_v1_courier_parcel_offers__offer_id__accept_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierParcelOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    decline_parcel_offer_api_v1_courier_parcel_offers__offer_id__decline_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeclineIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ParcelOfferOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    current_parcel_api_v1_courier_parcels_current_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierParcelOut"];
                };
            };
            /** @description No active parcel. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    arrived_at_pickup_api_v1_courier_parcels__parcel_id__arrived_at_pickup_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierParcelOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    picked_up_api_v1_courier_parcels__parcel_id__picked_up_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PickedUpIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierParcelOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    refuse_parcel_api_v1_courier_parcels__parcel_id__refuse_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RefuseIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierParcelOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    arrived_at_dropoff_api_v1_courier_parcels__parcel_id__arrived_at_dropoff_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierParcelOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    deliver_parcel_api_v1_courier_parcels__parcel_id__deliver_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ParcelDeliverIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourierParcelOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    report_parcel_issue_api_v1_courier_parcels__parcel_id__issue_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                parcel_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ParcelIssueIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ParcelIssueOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    parcel_earnings_api_v1_courier_parcel_earnings_get: {
        parameters: {
            query?: {
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_CourierParcelEarningOut_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    track_parcel_api_v1_public_parcels_track__token__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ParcelTrackingOut"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}

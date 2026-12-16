.. _vue-ui:


Vue-based UI
================

With 2.7.0, pywb introduces a new `Vue UI <https://vuejs.org/>`_ based system, which provides a more feature-rich representation of a web archive.


Overview
--------

Calendar UI
^^^^^^^^^^^

The new calendar UI provides a histogram and a clickable calendar representation of a web archive.

The calendar is rendered in place of the URL query page from versions before 2.7.0.

.. image:: images/vue-cal.png
  :width: 600
  :alt: Calendar UI Screenshot


Banner Replay UI
^^^^^^^^^^^^^^^^

The new banner histogram allows for zooming in on captures per year, month, week, and day.

Navigation preserves the different levels. The full calendar UI is also available as a dropdown by clicking the calendar icon.

The new banner should allow for faster navigation across multiple captures.

.. image:: images/vue-banner.png
  :width: 600
  :alt: Calendar UI Screenshot


Custom Logo
^^^^^^^^^^^

It is possible to configure a custom logo by setting ``ui.logo`` in ``config.yaml`` to a static file.

If omitted, the standard pywb logo will be used by default.

If set, the logo should point to a file in the static directory (default is ``static`` but can be changed via the ``static_dir`` config option).

For example, to use the file ``./static/my-logo.png`` as the logo, set:

.. code:: yaml

  ui:
    logo: my-logo.png


Logo URL
^^^^^^^^

It is possible to configure the logo to link to any URL by setting ``ui.logo_home_url`` in ``config.yml`` to the URL of your choice.

If omitted, the logo will not link to any page.

For example, to have the logo redirect to ``https://example.com/web-archive-landing-page``, set:

.. code:: yaml

  ui:
    logo_home_url: https://example.com/web-archive-landing-page


Printing
^^^^^^^^

As of pywb 2.8, the replay header includes a print button that prints the contents of the replay iframe.

This button can be disabled by setting ``ui.disable_printing`` in ``config.yaml`` to any value.

For example:

.. code:: yaml

  ui:
    disable_printing: true


Resource Timestamps
^^^^^^^^^^^^^^^^^^^

The replay header can show a list of all archived resources used to build the replayed page, with the time difference between when each resource and the page itself were captured.

This is turned off by default. It can be enabled by setting ``ui.enable_timediff`` in ``config.yaml``:

.. code:: yaml

  ui:
    enable_timediff: true

When enabled, a clock button appears to the right of the calendar and timeline buttons. It opens a list of every response loaded in the replay frame, including images, stylesheets, scripts, fonts, audio, video, data fetched by scripts and nested frames. For each resource it shows:

* the time difference to the page, as one whole unit: seconds, minutes, hours, days or years (of 365 days). A minus sign means the resource was captured before the page, a plus sign after it.
* the date and time of the capture that was served, as ``YYYY-MM-DD HH:MM:SS UTC``
* the archived ``Content-Type`` (``type/subtype``, without parameters such as ``charset``) and the archived HTTP status, as recorded before any rewriting by pywb
* the original URL, linking to the archived resource

The list also shows the capture time of the page and the largest differences before and after it.

The information comes only from the responses actually loaded by the browser, not from a separate index lookup. When the option is enabled, pywb adds a ``Server-Timing`` header to each response served from the archive, with the archived timestamp, archived HTTP status and archived media type of the capture used, for example::

  Server-Timing: replay-ts;desc="20200615120000", replay-status;desc="200", replay-mime;desc="image/png"

The banner reads these values with the browser's `Performance API <https://developer.mozilla.org/en-US/docs/Web/API/PerformanceResourceTiming/serverTiming>`_. Some browsers (notably Firefox) only expose this when using a secure context (HTTPS or ``localhost``); when this data is not available, the banner falls back to sending a ``HEAD`` request for each resource and reading the same header from the response. Only pywb replay URLs from the replayed page and its frames are listed, so pywb's own files (the banner, ``wombat.js`` and other static files) never appear.

A resource that pywb could not find in the archive is listed as *not archived*. If no timestamp could be read for a resource, it is shown as *unknown* rather than estimated. The list reflects the resources loaded when it was opened; resources loaded later, for example when scrolling, can be added with the refresh button.


Banner Colors
^^^^^^^^^^^^^

It is possible to configure the background color, text color, and button outlines of the header by setting values in the ``ui`` section of ``config.yaml``.

To customize the header background color, set ``ui.navbar_background_hex`` to the color's hex value, with the initial hash symbol (``#``) omitted. If omitted, ``#f8f9fa`` (Bootstrap 4's ``light``) will be used by default.

For example, to use the color ``#cff3ff`` as the banner color, set:

.. code:: yaml

  ui:
    navbar_background_hex: cff3ff

The navbar text color can similarly be set using the ``ui.navbar_color_hex`` setting.

The banner's buttons default to Bootstrap 4's ``btn-outline-dark``. To use light-outlined buttons instead, set ``ui.navbar_light_buttons`` equal to any value.


Updating the Vue UI
-------------------

The UI is contained within the ``pywb/vueui`` directory.

The Vue component sources can be found in ``pywb/vueui/src``.

Updating the UI requires ``node`` and ``yarn``.

To install and build, run:


.. code:: console

   cd pywb/vueui
   yarn install
   yarn build


This will generate the output to ``pywb/static/vue/vueui.js`` which is loaded from the default templates when the Vue UI rendering is enabled.

Additional styles for the banner are loaded from ``pywb/static/vue_banner.css``.

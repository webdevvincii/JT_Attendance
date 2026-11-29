/* Progressive enhancement: mobile menu, receipt toggle + voucher modal. */
document.addEventListener("DOMContentLoaded", () => {
  // Compact mobile navigation.
  const menuToggle = document.getElementById("menu-toggle");
  const mobileMenu = document.getElementById("mobile-menu");

  if (menuToggle && mobileMenu) {
    const setMenu = (open) => {
      mobileMenu.classList.toggle("hidden", !open);
      menuToggle.setAttribute("aria-expanded", String(open));
      menuToggle.setAttribute(
        "aria-label",
        open ? "Close navigation menu" : "Open navigation menu"
      );
    };

    setMenu(false);

    menuToggle.addEventListener("click", (event) => {
      event.stopPropagation();
      setMenu(mobileMenu.classList.contains("hidden"));
    });

    mobileMenu.querySelectorAll("a, button").forEach((item) => {
      item.addEventListener("click", () => setMenu(false));
    });

    document.addEventListener("click", (event) => {
      if (
        !mobileMenu.classList.contains("hidden") &&
        !event.target.closest(".mobile-header")
      ) {
        setMenu(false);
      }
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !mobileMenu.classList.contains("hidden")) {
        setMenu(false);
        menuToggle.focus();
      }
    });

    window.addEventListener("resize", () => {
      if (window.innerWidth > 900) setMenu(false);
    });
  }

  // Public registration: show the receipt field only for Fully Paid + GCash.
  const status = document.querySelector("#id_payment_status");
  const method = document.querySelector("#id_payment_method");
  const receiptWrap = document.querySelector("[data-receipt-wrap]");
  const receiptInput = document.querySelector("#id_receipt");

  if (status && method && receiptWrap) {
    function updateReceipt() {
      const required = status.value === "fully_paid" && method.value === "gcash";
      receiptWrap.classList.toggle("hidden", !required);
      if (receiptInput) receiptInput.required = required;
    }

    status.addEventListener("change", updateReceipt);
    method.addEventListener("change", updateReceipt);
    updateReceipt();
  }

  // Attendee dashboard: open the voucher dialog for the selected day.
  const modal = document.getElementById("voucher-modal");
  if (!modal) return;

  const form = document.getElementById("voucher-form");
  const codeInput = document.getElementById("voucher-code");
  const dayLabel = document.getElementById("voucher-day-label");

  function openVoucher(button) {
    form.action = button.dataset.voucherUrl;
    dayLabel.textContent = button.dataset.voucherLabel || "Selected day";
    codeInput.value = "";
    modal.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    codeInput.focus();
  }

  function closeVoucher() {
    modal.classList.add("hidden");
    document.body.style.overflow = "";
  }

  document.querySelectorAll("[data-voucher-day]").forEach((button) => {
    button.addEventListener("click", () => openVoucher(button));
  });

  document.querySelectorAll("[data-close-voucher]").forEach((element) => {
    element.addEventListener("click", closeVoucher);
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !modal.classList.contains("hidden")) {
      closeVoucher();
    }
  });

  // Keep the field strictly numeric and at most 6 characters.
  codeInput.addEventListener("input", () => {
    codeInput.value = codeInput.value.replace(/\D/g, "").slice(0, 6);
  });
});

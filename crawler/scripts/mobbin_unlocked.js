// Mobbin Unlocked content script from https://github.com/18hyacinthe/mobbin-unlocked/tree/imgbot
// Automatically unblurs paywalled screens and upscales Bytescale images to 1920px WebP.

const hideBanner = () => {
    document.querySelectorAll("aside").forEach(el => el.remove());
    document.querySelectorAll('[role="dialog"]').forEach(el => el.remove());
    document.body.style.overflow = "auto";
    document.documentElement.style.overflow = "auto";
};

const upscaleImages = (node) => {
    const images = node.querySelectorAll("img");

    for (let i = 0; i < images.length; i++) {
        try {
            const url = new URL(images[i].src);
            if (
                url.hostname === "bytescale.mobbin.com" &&
                url.pathname.includes("app_screens")
            ) {
                const modUrl = new URL(url.pathname, url.origin);
                modUrl.searchParams.set("f", "webp");
                modUrl.searchParams.set("w", "1920");
                modUrl.searchParams.set("q", "85");
                modUrl.searchParams.set("fit", "shrink-cover");
                images[i].src = modUrl.toString();

                // get the parent div of the image and remove the blur effect
                const parent = images[i].parentNode;
                if (parent) {
                    parent.className =
                        "grow after:absolute after:inset-0 after:rounded-[--border-radius] after:shadow-image-inset";
                }
            }
        } catch (e) {}
    }
};

(async () => {
    const body = document.querySelector("body");
    if (!body) return;

    const observer = new MutationObserver((mutationsList) => {
        for (const mutation of mutationsList) {
            if (mutation.type === "childList") {
                upscaleImages(body);
                hideBanner();
            }
        }
    });

    observer.observe(body, { childList: true, subtree: true });

    hideBanner();
    upscaleImages(body);

    // Auto-scroll through virtual grid
    for (let i = 0; i < 8; i++) {
        window.scrollBy(0, 1800);
        hideBanner();
        upscaleImages(body);
        await new Promise(r => setTimeout(r, 500));
    }
})();

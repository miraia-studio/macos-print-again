"use strict";
document.addEventListener("DOMContentLoaded", function () {
  var block = document.querySelector("div.search");
  var field = document.getElementById("q");
  var find = document.getElementById("find");
  var hint = document.querySelector("p.search-hint");
  var none = document.querySelector("p.search-none");
  var results = document.getElementById("results");
  var count = document.getElementById("result-count");
  var limit = 8;
  var models = [];
  if (block === null || field === null || results === null || count === null) {
    return;
  }
  function normal(text) {
    return text.toLowerCase().replace(/[^a-z0-9]/g, "");
  }
  function fill(text, values) {
    return text.replace(/\{(\w+)\}/g, function (all, name) {
      return String(values[name]);
    });
  }
  document.querySelectorAll("details.brand ul.model-list > li").forEach(function (item) {
    var link = item.querySelector("a.model-name");
    if (link === null) {
      return;
    }
    models.push({
      name: link.textContent,
      page: link.getAttribute("href"),
      download: item.getAttribute("data-download"),
      tested: item.getAttribute("data-tested"),
      key: normal(link.textContent)
    });
  });
  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text) {
      node.textContent = text;
    }
    return node;
  }
  function anchor(className, text, href) {
    var node = element("a", className, text);
    node.href = href;
    if (node.hostname !== window.location.hostname) {
      node.target = "_blank";
      node.rel = "noopener noreferrer";
    }
    return node;
  }
  function card(model) {
    var box = element("div", "result-card");
    var actions = element("p", "result-actions");
    var download = anchor("download", "Download the installer", model.download);
    if (download.hostname === window.location.hostname) {
      download.setAttribute("download", "");
    }
    download.addEventListener("click", function () {
      window.setTimeout(function () {
        window.location.assign(model.page + "#install");
      }, 500);
    });
    actions.appendChild(download);
    actions.appendChild(document.createTextNode(" "));
    actions.appendChild(anchor("", "Steps for this model", model.page));
    box.appendChild(element("p", "result-name", model.name));
    box.appendChild(element("p", "result-status", model.tested));
    box.appendChild(actions);
    return box;
  }
  function show() {
    var query = normal(field.value);
    var found;
    var exact;
    var list;
    while (results.firstChild) {
      results.removeChild(results.firstChild);
    }
    count.textContent = "";
    if (none !== null) {
      none.hidden = true;
    }
    if (query === "") {
      return;
    }
    found = models.filter(function (model) {
      return model.key.indexOf(query) !== -1;
    });
    exact = found.filter(function (model) {
      return model.key === query;
    });
    if (exact.length === 1) {
      found = exact;
    }
    if (found.length === 0) {
      if (none !== null) {
        none.hidden = false;
      }
      return;
    }
    if (found.length === 1) {
      results.appendChild(card(found[0]));
      return;
    }
    list = element("ul", "match-list");
    found.slice(0, limit).forEach(function (model) {
      var item = element("li", "");
      var pick = element("button", "match-pick", model.name);
      pick.type = "button";
      pick.addEventListener("click", function () {
        field.value = model.name;
        show();
      });
      item.appendChild(pick);
      list.appendChild(item);
    });
    results.appendChild(list);
    if (found.length > limit) {
      count.textContent = fill("{count} printers match. The first {limit} are shown. Type more of the model name, or choose yours:", {count: found.length, limit: limit});
    } else {
      count.textContent = fill("{count} printers match. Choose yours:", {count: found.length});
    }
  }
  block.hidden = false;
  if (hint !== null) {
    hint.hidden = true;
  }
  field.addEventListener("input", show);
  if (find !== null) {
    find.addEventListener("click", function () {
      show();
      if (normal(field.value) === "") {
        count.textContent = "Type the model name first, for example 1610.";
      }
      field.focus();
    });
  }
  show();
});

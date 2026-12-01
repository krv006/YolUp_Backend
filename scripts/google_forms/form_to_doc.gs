/**
 * Google Form (Quiz rejimi) -> YolUp uchun Google Doc.
 *
 * Formaning savollari va TO'G'RI JAVOBLARI oddiy matnli Google Doc'ga yoziladi (YolUp "Google Doc" import formati),
 * Doc "havolasi bor hamma ko'ra oladi" qilib ulashiladi. Havolani YolUp'dagi "Google Doc'dan import" oynasiga qo'yasiz.
 *
 * O'rnatish (bir marta): formani tahrirlash sahifasida  ⋮ (uch nuqta) > Skript muharriri > shu kodni qo'ying > saqlang >
 * formani qayta yuklang. Yuqorida "YolUp" menyusi paydo bo'ladi.
 * Ishlatish: YolUp > "Savollarni YolUp uchun tayyorlash". Birinchi marta Google ruxsat so'raydi (faqat sizning formangiz va Doc yaratish).
 *
 * Faqat variantli savollar (bitta javob, bir nechta javob, ochiladigan ro'yxat) olinadi; boshqa turlar o'tkazib yuboriladi
 * va xabarda ko'rsatiladi. To'g'ri javobi belgilanmagan savol YolUp'da "javob topilmadi" deb belgilanadi.
 */

function onOpen() {
  FormApp.getUi().createMenu('YolUp').addItem('Savollarni YolUp uchun tayyorlash', 'formToDoc').addToUi();
}

/** Formani matnga aylantiradi. Qaytaradi: {text, skipped: [sarlavhalar], noAnswer: [savol raqamlari], count}. Testlash uchun alohida. */
function buildQuizText_(form) {
  var lines = [form.getTitle() || 'Test', ''];
  var skipped = [];
  var noAnswer = [];
  var number = 0;
  form.getItems().forEach(function (item) {
    var type = item.getType();
    var choices, multiple = false;
    if (type === FormApp.ItemType.MULTIPLE_CHOICE) {
      choices = item.asMultipleChoiceItem().getChoices();
    } else if (type === FormApp.ItemType.LIST) {
      choices = item.asListItem().getChoices();
    } else if (type === FormApp.ItemType.CHECKBOX) {
      choices = item.asCheckboxItem().getChoices();
      multiple = true;
    } else {
      if (type !== FormApp.ItemType.SECTION_HEADER && type !== FormApp.ItemType.PAGE_BREAK && type !== FormApp.ItemType.IMAGE && type !== FormApp.ItemType.VIDEO) {
        skipped.push(item.getTitle() || String(type));
      }
      return;
    }
    if (!choices || choices.length < 2) {
      skipped.push(item.getTitle());
      return;
    }
    number++;
    lines.push(number + '. ' + String(item.getTitle()).replace(/\s+/g, ' ').trim());
    var letters = [];
    choices.forEach(function (choice, index) {
      var letter = String.fromCharCode(65 + (index % 26));
      lines.push(letter + ') ' + String(choice.getValue()).replace(/\s+/g, ' ').trim());
      if (choice.isCorrectAnswer()) letters.push(letter);
    });
    if (letters.length) {
      lines.push("To'g'ri javob: " + letters.join(', '));
    } else {
      noAnswer.push(number);
    }
    lines.push('');
  });
  return { text: lines.join('\n'), skipped: skipped, noAnswer: noAnswer, count: number };
}

function formToDoc() {
  var ui = FormApp.getUi();
  var form = FormApp.getActiveForm();
  var built = buildQuizText_(form);
  if (!built.count) {
    ui.alert('YolUp', "Formada variantli savol topilmadi (bitta javob, bir nechta javob yoki ochiladigan ro'yxat).", ui.ButtonSet.OK);
    return;
  }
  var doc = DocumentApp.create((form.getTitle() || 'Test') + ' (YolUp uchun)');
  doc.getBody().setText(built.text);
  doc.saveAndClose();
  DriveApp.getFileById(doc.getId()).setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);
  var message = built.count + " ta savol tayyor.\n\nHavola (YolUp'dagi \"Google Doc'dan import\" oynasiga qo'ying):\n" + doc.getUrl();
  if (!form.isQuiz()) {
    message += "\n\nDIQQAT: forma Quiz rejimida emas, shuning uchun to'g'ri javoblar yo'q. Sozlamalar > Testlar > \"Buni test qilish\" ni yoqing va to'g'ri javoblarni belgilang.";
  } else if (built.noAnswer.length) {
    message += '\n\nTo\'g\'ri javobi belgilanmagan savollar: ' + built.noAnswer.join(', ') + '.';
  }
  if (built.skipped.length) {
    message += "\n\nO'tkazib yuborilgan (variantli emas): " + built.skipped.join('; ');
  }
  ui.alert('YolUp', message, ui.ButtonSet.OK);
}
